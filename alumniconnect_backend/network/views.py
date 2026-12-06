from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Case, IntegerField, Q, Value, When
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.views.decorators.http import require_POST

from accounts.models import User
from content.models import Topic
from profiles.models import Profile, School

from .models import Block, Connection
from .services import ACTIONS, block, connection_action, report, unblock

PAGE_SIZE = 15


def members():
    return Profile.objects.filter(user__is_active=True, approved_at__isnull=False).exclude(member_id=None).select_related("user", "olevel_school", "alevel_school", "field")


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def with_states(user, profiles):
    profiles = list(profiles)
    states = Connection.states(user, [p.user_id for p in profiles])
    for p in profiles:
        p.state = states.get(p.user_id, "none")
    return profiles


INVITE_PAGE = 10


def pending_invitations(user):
    return (Connection.objects.filter(to_user=user, status="pending")
            .select_related("from_user__profile__olevel_school", "from_user__profile__alevel_school").order_by("-created_at", "-pk"))


def describe_invitations(user, rows):
    """Adds the sender's profile and a short line: same class, or how many connections are shared."""
    rows = list(rows)
    mine = Connection.connected_ids(user)
    my_classes = set(user.profile.classes)
    for inv in rows:
        profile = inv.from_user.profile
        inv.profile = profile
        shared = len(mine & Connection.connected_ids(inv.from_user))
        if my_classes & set(profile.classes):
            inv.line = "Your class"
        elif shared:
            inv.line = f"{shared} shared connection{'s' if shared != 1 else ''}"
        else:
            inv.line = ""
        if inv.asked_profile:
            inv.line = (inv.line + ". " if inv.line else "") + "Asked to see your profile"
    return rows


def suggested(profile):
    """People you may know, for paging: your class first, then your schools, then the newest members. People already linked are left out."""
    user = profile.user
    linked = Connection.objects.filter(Q(from_user=user) | Q(to_user=user)).values_list("from_user_id", "to_user_id")
    skip = {i for pair in linked for i in pair} | {user.pk} | Block.ids(user)
    class_q, school_q = Q(pk__in=[]), Q(pk__in=[])
    for school_id, year in profile.classes:
        class_q |= Q(olevel_school_id=school_id, olevel_year=year) | Q(alevel_school_id=school_id, alevel_year=year)
        school_q |= Q(olevel_school_id=school_id) | Q(alevel_school_id=school_id)
    return (members().filter(show_in_search=True).exclude(user_id__in=skip)
            .annotate(rank=Case(When(class_q, then=Value(0)), When(school_q, then=Value(1)), default=Value(2), output_field=IntegerField()))
            .order_by("rank", "-created_at", "pk"))


def filter_values():
    """Class years and countries that members actually have, for the directory filters."""
    years = sorted({y for pair in members().values_list("olevel_year", "alevel_year") for y in pair if y}, reverse=True)
    countries = sorted({c for c in members().values_list("country", flat=True) if c})
    return years, countries


# ─────────────────────────────────────────────────────────────
# DIRECTORY
# ─────────────────────────────────────────────────────────────
def directory(request):
    user = request.user
    g = request.GET
    q, year, school, country, field = g.get("q", "").strip()[:80], _int(g.get("year")), _int(g.get("school")), g.get("country", "").strip()[:80], _int(g.get("field"))
    show = "connections" if g.get("show") == "connections" else "everyone"

    qs = members().exclude(user=user).exclude(user_id__in=Block.ids(user))
    qs = qs.filter(Q(show_in_search=True) | Q(user_id__in=Connection.connected_ids(user))) if show == "everyone" else qs
    if show == "connections":
        qs = qs.filter(user_id__in=Connection.connected_ids(user))
    if q:
        for word in q.split()[:4]:
            qs = qs.filter(Q(user__first_name__icontains=word) | Q(user__last_name__icontains=word) | Q(headline__icontains=word)
                           | Q(city__icontains=word) | Q(workplace__icontains=word, show_workplace=True))
    if year:
        qs = qs.filter(Q(olevel_year=year) | Q(alevel_year=year))
    if school:
        qs = qs.filter(Q(olevel_school_id=school) | Q(alevel_school_id=school))
    if country:
        qs = qs.filter(country__iexact=country)
    if field:
        qs = qs.filter(field_id=field)
    page = Paginator(qs.order_by("user__first_name", "user__last_name", "pk"), PAGE_SIZE).get_page(g.get("page"))
    people = with_states(user, page.object_list)

    params = g.copy()
    params.pop("page", None)
    params.pop("partial", None)
    context = {"page": page, "people": people, "params": params.urlencode(), "show": show, "filters": {"q": q, "year": year, "school": school, "country": country, "field": field},
               "filtered": any([q, year, school, country, field])}
    if g.get("partial") or request.headers.get("X-Requested-With") == "fetch":
        return JsonResponse({"html": render_to_string("network_results.html", context, request)})

    inv_page = Paginator(pending_invitations(user), INVITE_PAGE).get_page(g.get("ipage"))
    invitations = describe_invitations(user, inv_page.object_list)
    mine = Connection.connected_ids(user)
    years, countries = filter_values()
    context.update({
        "invitations": invitations, "inv_page": inv_page, "connections": len(mine), "years": years, "countries": countries,
        "schools": School.objects.filter(is_active=True), "fields": Topic.objects.filter(kind="field"), "nav_key": "network",
    })
    return render(request, "network.html", context)


# ─────────────────────────────────────────────────────────────
# CONNECT, ACCEPT, IGNORE, WITHDRAW, REMOVE
# ─────────────────────────────────────────────────────────────
@require_POST
def act(request, public_id, action):
    if action not in ACTIONS:
        raise Http404()
    me = request.user
    other = get_object_or_404(User, public_id=public_id, is_active=True, profile__member_id__isnull=False)
    if other == me:
        raise Http404()
    done, message = connection_action(me, other, action)
    if not done:
        return _answer(request, other, message, status=400)
    return _answer(request, other, message)


def _answer(request, other, message, status=200):
    state = Connection.states(request.user, [other.pk]).get(other.pk, "none")
    if request.headers.get("X-Requested-With") != "fetch":
        if message:
            (messages.error if status >= 400 else messages.success)(request, message)
        nxt = request.POST.get("next", "")
        return redirect(nxt if nxt.startswith("/portal/") else "network:directory")
    profile = other.profile
    profile.state = state
    html = render_to_string("connect_buttons.html", {"p": profile, "size": request.POST.get("size", "")}, request)
    return JsonResponse({"ok": status < 400, "state": state, "html": html, "message": message,
                         "connections": len(Connection.connected_ids(request.user)),
                         "invitations": Connection.objects.filter(to_user=request.user, status="pending").count()}, status=status)


# ─────────────────────────────────────────────────────────────
# BLOCK, UNBLOCK AND REPORT
# ─────────────────────────────────────────────────────────────
def _member(request, public_id):
    other = get_object_or_404(User, public_id=public_id, is_active=True, profile__member_id__isnull=False)
    if other == request.user:
        raise Http404()
    return other


@require_POST
def block_member(request, public_id):
    other = _member(request, public_id)
    messages.success(request, block(request.user, other))
    return redirect("network:blocked")


@require_POST
def unblock_member(request, public_id):
    other = _member(request, public_id)
    messages.success(request, unblock(request.user, other))
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/portal/") else "network:blocked")


@require_POST
def report_member(request, public_id):
    other = _member(request, public_id)
    done, message = report(request.user, other, request.POST.get("reason", ""), request.POST.get("note", ""))
    (messages.success if done else messages.error)(request, message)
    if done and request.POST.get("block") == "1":
        block(request.user, other)
        return redirect("network:blocked")
    return redirect("portal:member", public_id=other.public_id)


def blocked_list(request):
    rows = Block.objects.filter(blocker=request.user).select_related("blocked__profile")
    page = Paginator(rows, 20).get_page(request.GET.get("page"))
    return render(request, "network_blocked.html", {"page": page, "items": page.object_list, "nav_key": "profile"})
