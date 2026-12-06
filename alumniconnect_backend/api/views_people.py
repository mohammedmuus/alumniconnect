from datetime import timedelta

from django.db import IntegrityError
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from profiles import tours
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from accounts.models import User
from alumniconnect.queries import match_words
from assessments.models import TestInvite
from audit.utils import log
from emails.utils import send_branded
from events.models import Registration
from feed.models import SavedPost
from giving.models import Campaign
from jobs.models import SavedJob
from mentoring.models import MentorOffer, MentorRequest
from network.models import REPORT_REASONS, Block, Connection, ProfileView
from network.reasons import add_reasons
from tastes import services as tastes
from network.services import ACTIONS, block, connection_action, report, unblock
from network.views import describe_invitations, filter_values, members, pending_invitations, suggested, with_states
from portal.context import workspaces
from portal.views_jobs import ApplyForm, forget_cv, keep_cv
from portal.forms import ChangePasswordForm, CloseAccountForm, PrivacyForm, ProfileForm
from portal.views import suggestions
from profiles.models import Profile
from profiles.services import erase_member
from scheduling.models import Invite

from . import serial
from .base import fail, form_fail, limited, ok, page_of
from .tokens import end_all


def _other(public_id):
    return get_object_or_404(User.objects.select_related("profile"), public_id=public_id, is_active=True, profile__member_id__isnull=False)


# ─────────────────────────────────────────────────────────────
# HOME
# ─────────────────────────────────────────────────────────────
@api_view(["GET"])
def home(request):
    user, profile = request.user, request.user.profile
    now = timezone.now()
    going = Registration.objects.filter(user=user, event__status="published", event__starts_at__gte=now).exclude(payment_status="failed").select_related("event")
    class_q = Q(pk__in=[])
    for school_id, year in profile.classes:
        class_q |= Q(olevel_school_id=school_id, olevel_year=year) | Q(alevel_school_id=school_id, alevel_year=year)
    campaign = next((c for c in Campaign.objects.filter(is_active=True) if not c.is_complete), None)
    people = add_reasons(user, with_states(user, suggestions(profile, 6)))
    return ok({
        "me": {**serial.person(request, user), "approval": serial.approval_state(request, profile), "tour": tours.state(profile, "app")},
        "ask_interests": not tastes.chosen(user),
        "tools": workspaces(user, profile),
        "stats": {
            "connections": len(Connection.connected_ids(user)),
            "views": ProfileView.objects.filter(profile_user=user, day__gte=timezone.localdate() - timedelta(days=90)).count(),
            "going": going.count(), "saved_jobs": SavedJob.objects.filter(user=user).count(), "saved_posts": SavedPost.objects.filter(user=user).count(),
            "mentoring": MentorRequest.objects.filter(Q(mentor=user) | Q(mentee=user), status__in=["pending", "accepted"]).count(),
            "classmates": members().exclude(user=user).filter(class_q).count(),
            "invites": Invite.objects.filter(user=user, status="invited", session__cancelled_at__isnull=True).count()
                       + TestInvite.objects.filter(user=user, status__in=["invited", "started"]).count(),
            "invitations": Connection.objects.filter(to_user=user, status="pending").count(),
        },
        "going": [{"slug": r.event.slug, "title": r.event.title, "place": r.event.place, "starts_at": serial.stamp(r.event.starts_at)} for r in going[:3]],
        "people": [{**serial.person(request, p.user, p.state), "reason": p.reason} for p in people],
        "campaign": {"id": campaign.pk, "slug": campaign.slug, "title": campaign.title, "percent": campaign.percent} if campaign else None,
    })


# ─────────────────────────────────────────────────────────────
# MY PROFILE AND SETTINGS
# ─────────────────────────────────────────────────────────────
@api_view(["POST", "DELETE"])
@parser_classes([MultiPartParser, FormParser])
def my_cv(request):
    """POST a PDF or Word file as "cv" to keep it for one tap applications. DELETE removes it."""
    profile = request.user.profile
    if request.method == "DELETE":
        forget_cv(profile)
        return ok({"cv_name": ""}, "Your saved CV is removed.")
    form = ApplyForm({}, request.FILES)
    if not form.is_valid() or not form.cleaned_data.get("cv"):
        return fail(" ".join(e for errs in form.errors.values() for e in errs) or "Choose a PDF or Word file.")
    keep_cv(profile, form.cleaned_data["cv"])
    return ok({"cv_name": profile.cv_name}, "Your CV is saved for one tap applications.")


@api_view(["GET", "POST"])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def me(request):
    profile = request.user.profile
    if request.method == "POST":
        form = ProfileForm(request.data, request.FILES, instance=profile)
        if not form.is_valid():
            return form_fail(form)
        form.save()
        profile.refresh_from_db()
    connections = len(Connection.connected_ids(request.user))
    return ok({"profile": serial.profile_detail(request, profile, request.user, connections=connections,
                                                offer=MentorOffer.objects.filter(mentor=request.user).first())},
              "Your profile is saved." if request.method == "POST" else "")


@api_view(["POST", "DELETE"])
def push_device(request):
    """POST {"token", "platform"} registers this phone for push notifications. DELETE ?token= removes it, when signing out."""
    from notifications.models import PushDevice

    token = str(request.data.get("token", "") or request.query_params.get("token", "")).strip()[:300]
    if len(token) < 20:
        return fail("Missing token.")
    if request.method == "DELETE":
        PushDevice.objects.filter(token=token, user=request.user).delete()
        return ok({})
    platform = "ios" if request.data.get("platform") == "ios" else "android"
    PushDevice.objects.update_or_create(token=token, defaults={"user": request.user, "platform": platform})
    # A phone keeps at most the last five tokens per member.
    extra = PushDevice.objects.filter(user=request.user).order_by("-last_seen").values_list("pk", flat=True)[5:]
    PushDevice.objects.filter(pk__in=list(extra)).delete()
    return ok({"push": True})


@api_view(["POST"])
def tour_done(request):
    """{"which": "first" | "news"}: the member closed the welcome tour or the update tour in the app."""
    from profiles.tours import done

    which = str(request.data.get("which", ""))
    done(request.user.profile, "app" if which == "first" else "news" if which == "news" else "")
    return ok({})


@api_view(["GET"])
def id_card(request):
    """The member ID card as a picture, for the app. The PDF opens through a download link."""
    from django.http import HttpResponse

    from profiles.idcard import card_png

    profile = request.user.profile
    if not profile.member_id:
        return fail("Your ID card is ready once your membership is confirmed.", 404)
    response = HttpResponse(card_png(profile), content_type="image/png")
    response["Cache-Control"] = "private, no-store"
    return response


@api_view(["POST"])
def privacy(request):
    profile = request.user.profile
    data = {k: request.data.get(k, getattr(profile, k)) for k in PrivacyForm.Meta.fields}
    form = PrivacyForm({k: v for k, v in data.items() if v not in (False, "false", "False", "0", 0)}, instance=profile)
    if not form.is_valid():
        return form_fail(form)
    form.save()
    return ok({"settings": {k: getattr(profile, k) for k in PrivacyForm.Meta.fields}}, "Settings saved.")


@api_view(["POST"])
def password(request):
    form = ChangePasswordForm(request.user, request.data)
    if not form.is_valid():
        return form_fail(form)
    user = request.user
    user.set_password(form.cleaned_data["password1"])
    user.save()
    end_all(user, "password changed")
    log(request._request, "changed", f"Member: {user}", "Password changed in the app")
    return ok(message="Your password is changed. Sign in again with the new password.")


@api_view(["POST"])
def close_account(request):
    """Both app stores ask for this: the account and personal details go, gift records stay without a name."""
    form = CloseAccountForm(request.user, request.data)
    if not form.is_valid():
        return form_fail(form)
    user = request.user
    email = user.email
    log(request._request, "deleted", f"Member account {user.profile.member_id}", "Closed by the member in the app")
    end_all(user, "account closed")
    erase_member(user)
    send_branded(email, "Your Alumni Connect account is closed", "member_closed", {})
    return ok(message="Your account is closed.")


# ─────────────────────────────────────────────────────────────
# MEMBERS AND CONNECTIONS
# ─────────────────────────────────────────────────────────────
@api_view(["GET"])
def directory(request):
    user, g = request.user, request.query_params
    show = "connections" if g.get("show") == "connections" else "everyone"
    mine = Connection.connected_ids(user)
    qs = members().exclude(user=user).exclude(user_id__in=Block.ids(user))
    qs = qs.filter(user_id__in=mine) if show == "connections" else qs.filter(Q(show_in_search=True) | Q(user_id__in=mine))
    q = (g.get("q") or "").strip()[:80]
    for word in q.split()[:4]:
        qs = qs.filter(Q(user__first_name__icontains=word) | Q(user__last_name__icontains=word) | Q(headline__icontains=word)
                       | Q(city__icontains=word) | Q(workplace__icontains=word, show_workplace=True))
    for name, lookup in (("year", ("olevel_year", "alevel_year")), ("school", ("olevel_school_id", "alevel_school_id"))):
        value = g.get(name, "")
        if value.isdigit():
            qs = qs.filter(Q(**{lookup[0]: int(value)}) | Q(**{lookup[1]: int(value)}))
    if g.get("country"):
        qs = qs.filter(country__iexact=g["country"][:80])
    if (g.get("field") or "").isdigit():
        qs = qs.filter(field_id=int(g["field"]))
    page, meta = page_of(request, qs.order_by("user__first_name", "user__last_name", "pk"))
    people = with_states(user, page.object_list)
    return ok({"people": [serial.person(request, p.user, p.state) for p in people], **meta})


@api_view(["GET"])
def invitations(request):
    """Invitations waiting for you, twenty a page, newest first."""
    page, meta = page_of(request, match_words(pending_invitations(request.user), request.query_params.get("q", ""), "from_user__first_name", "from_user__last_name"))
    rows = describe_invitations(request.user, page.object_list)
    return ok({"invitations": [{**serial.person(request, r.from_user, "received"), "sent_at": serial.stamp(r.created_at), "line": r.line}
                               for r in rows], **meta})


@api_view(["GET"])
def suggested_people(request):
    """People you may know, twenty a page."""
    page, meta = page_of(request, match_words(suggested(request.user.profile), request.query_params.get("q", ""), "user__first_name", "user__last_name", "headline", "city"))
    found = add_reasons(request.user, list(page.object_list))
    return ok({"people": [{**serial.person(request, p.user, "none"), "reason": p.reason} for p in found], **meta})


@api_view(["GET"])
def directory_filters(request):
    """Choices for the directory: schools, class years, countries and fields."""
    from content.models import Topic
    from profiles.models import School

    years, countries = filter_values()
    return ok({"schools": [{"id": s.pk, "name": s.name} for s in School.objects.filter(is_active=True)], "years": years,
               "countries": countries, "fields": [{"id": t.pk, "name": t.name} for t in Topic.objects.filter(kind="field")],
               "connections": len(Connection.connected_ids(request.user)),
               "invitations": Connection.objects.filter(to_user=request.user, status="pending").count()})


@api_view(["GET"])
def member(request, public_id):
    other = _other(public_id)
    if other.pk == request.user.pk:
        return me(request._request)
    if Block.objects.filter(blocker=other, blocked=request.user).exists():
        return fail("Not found.", 404)
    if Block.objects.filter(blocker=request.user, blocked=other).exists():
        return ok({"blocked": True, "profile": serial.person(request, other, "none")})
    try:
        ProfileView.objects.get_or_create(profile_user=other, viewer=request.user, day=timezone.localdate())
    except IntegrityError:
        pass
    state = Connection.states(request.user, [other.pk]).get(other.pk, "none")
    profile = Profile.objects.select_related("olevel_school", "alevel_school", "field").get(user=other)
    return ok({"profile": serial.profile_detail(request, profile, request.user, state, len(Connection.connected_ids(other)),
                                                MentorOffer.objects.filter(mentor=other, is_open=True).first())})


@api_view(["POST"])
def member_block(request, public_id):
    """Blocks a member, or with {"block": false} unblocks them."""
    other = _other(public_id)
    if other.pk == request.user.pk:
        return fail("That is your own profile.")
    if request.data.get("block", True) in (False, "false", "0", 0):
        return ok({"blocked": False}, unblock(request.user, other))
    return ok({"blocked": True}, block(request.user, other))


@api_view(["POST"])
def member_report(request, public_id):
    other = _other(public_id)
    if other.pk == request.user.pk:
        return fail("That is your own profile.")
    done, message = report(request.user, other, str(request.data.get("reason", "")), str(request.data.get("note", ""))[:600])
    if not done:
        return fail(message)
    if request.data.get("block") in (True, "true", "1", 1):
        block(request.user, other)
    return ok({}, message)


@api_view(["GET"])
def blocked_members(request):
    """People this member blocked, twenty a page."""
    rows = Block.objects.filter(blocker=request.user).select_related("blocked__profile")
    page, meta = page_of(request, rows)
    return ok({"people": [{**serial.person(request, b.blocked, "none"), "blocked_at": serial.stamp(b.created_at)} for b in page.object_list],
               "reasons": [{"key": k, "label": label} for k, label in REPORT_REASONS], **meta})


@api_view(["GET"])
def report_reasons(request):
    return ok({"reasons": [{"key": k, "label": label} for k, label in REPORT_REASONS]})


@api_view(["POST"])
def connection(request, public_id, action):
    if action not in ACTIONS:
        return fail("That action is not known.", 404)
    other = _other(public_id)
    if other.pk == request.user.pk:
        return fail("That is your own profile.")
    if limited(request, "connect-act", 120, 3600):
        return fail("Please wait a little and try again.", 429)
    done, message = connection_action(request.user, other, action)
    if not done:
        return fail(message)
    state = Connection.states(request.user, [other.pk]).get(other.pk, "none")
    return ok({"state": state, "connections": len(Connection.connected_ids(request.user)),
               "invitations": Connection.objects.filter(to_user=request.user, status="pending").count()}, message)


@api_view(["GET"])
def people(request):
    """Names for @mentions and for sending something to a connection."""
    q = (request.query_params.get("q") or "").strip()[:40]
    mine = Connection.connected_ids(request.user)
    qs = (User.objects.filter(is_active=True, profile__member_id__isnull=False).exclude(pk=request.user.pk).exclude(pk__in=Block.ids(request.user))
          .select_related("profile__olevel_school", "profile__alevel_school"))
    for word in q.split()[:3]:
        qs = qs.filter(Q(first_name__icontains=word) | Q(last_name__icontains=word))
    if request.query_params.get("for") == "message":
        qs = qs.filter(pk__in=mine)
    found = sorted(qs[:40], key=lambda u: (u.pk not in mine, u.first_name.lower(), u.last_name.lower()))[:10]
    return ok({"people": [serial.person(request, u) for u in found]})


# ─────────────────────────────────────────────────────────────
# SEARCH
# The same search as the portal: people, posts, events, jobs and mentors.
# ─────────────────────────────────────────────────────────────
@api_view(["GET"])
def search(request):
    from portal.search import KINDS
    from portal.search import search as run

    from .views_work import _offer

    user, g = request.user, request.query_params
    kind = g.get("kind", "all")
    if limited(request, "search", 120, 600):
        return fail("Please wait a little and try again.", 429)
    page = int(g.get("page")) if str(g.get("page", "")).isdigit() else 1
    found = run(user, g.get("q", ""), kind, limit=5 if kind == "all" else 20, page=max(1, page))
    return ok({
        "q": (g.get("q") or "").strip()[:80], "page": max(1, page), "has_more": bool(found.get("more")) and kind != "all",
        "kinds": [{"key": k, "label": label} for k, label in KINDS],
        "people": [serial.person(request, p.user, p.state) for p in found.get("people", [])],
        "posts": [serial.post(request, p, user) for p in found.get("posts", [])],
        "events": [serial.event(request, e) for e in found.get("events", [])],
        "jobs": [serial.job(request, j, user) for j in found.get("jobs", [])],
        "mentors": [_offer(request, o) for o in found.get("mentors", [])],
    })
