import json
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import logout, update_session_auth_hash
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_POST

from accounts.models import User
from alumniconnect.queries import keep, match_list, match_words
from audit.utils import log
from dashboard.access import file_response, pdf
from emails.utils import send_branded
from assessments.models import TestInvite
from events.models import Registration
from feed.models import AUDIENCES, SavedPost
from feed.services import member_photos
from feed.views import feed_context
from giving.models import Campaign
from jobs.models import SavedJob
from mentoring.models import MentorOffer, MentorRequest
from network.models import REPORT_REASONS, Block, Connection, ProfileView
from network.reasons import add_reasons
from network.views import with_states
from notifications import prefs as note_prefs
from tastes import services as tastes
from tastes.models import Interest
from profiles.idcard import card_pdf, card_png
from profiles.models import Profile
from profiles.services import erase_member
from scheduling.models import Invite
from siteconfig.models import SiteSettings

from .forms import ChangePasswordForm, CloseAccountForm, PrivacyForm, ProfileForm
from .views_auth import signin


def _me(request):
    return request.user.profile


def suggestions(profile, limit=4):
    """Members from the same school and class first, then the same school. People already linked are left out."""
    user = profile.user
    linked = Connection.objects.filter(Q(from_user=user) | Q(to_user=user)).values_list("from_user_id", "to_user_id")
    skip = {i for pair in linked for i in pair}
    qs = (Profile.objects.filter(user__is_active=True, show_in_search=True, approved_at__isnull=False).exclude(member_id=None).exclude(pk=profile.pk)
          .exclude(user_id__in=skip).select_related("user", "olevel_school", "alevel_school"))
    school, year = profile.id_school, profile.id_year
    same_class = list(qs.filter(Q(olevel_school=school, olevel_year=year) | Q(alevel_school=school, alevel_year=year))[:limit])
    if len(same_class) < limit and school:
        more = qs.filter(Q(olevel_school=school) | Q(alevel_school=school)).exclude(pk__in=[p.pk for p in same_class])[: limit - len(same_class)]
        same_class += list(more)
    if len(same_class) < limit:
        same_class += list(qs.exclude(pk__in=[p.pk for p in same_class]).order_by("-created_at")[: limit - len(same_class)])
    return same_class


# ─────────────────────────────────────────────────────────────
# HOME
# ─────────────────────────────────────────────────────────────
def root(request):
    if request.user.is_authenticated and hasattr(request.user, "profile"):
        return redirect("portal:home")
    return signin(request)


def home(request):
    profile = _me(request)
    user = request.user
    now = timezone.now()
    if request.headers.get("X-Requested-With") == "fetch":
        ctx = feed_context(request)
        return JsonResponse({"html": render_to_string("feed_stream.html", ctx, request), "more": ctx["more"], "before": ctx["cursor"]})
    going = Registration.objects.filter(user=user, event__status="published", event__starts_at__gte=now).exclude(payment_status="failed").select_related("event")
    classmates = Profile.objects.filter(user__is_active=True).exclude(member_id=None).exclude(pk=profile.pk)
    class_q = Q(pk__in=[])
    for school, year in profile.classes:
        class_q |= Q(olevel_school_id=school, olevel_year=year) | Q(alevel_school_id=school, alevel_year=year)
    context = {
        "profile": profile,
        "people": add_reasons(user, with_states(user, suggestions(profile, 3))),
        "going": going[:3],
        "campaign": next((c for c in Campaign.objects.filter(is_active=True) if not c.is_complete), None),
        "stats": {
            "connections": len(Connection.connected_ids(user)),
            "views": ProfileView.objects.filter(profile_user=user, day__gte=timezone.localdate() - timedelta(days=90)).count(),
            "going": going.count(),
            "saved_jobs": SavedJob.objects.filter(user=user).count(),
            "saved_posts": SavedPost.objects.filter(user=user).count(),
            "mentoring": MentorRequest.objects.filter(Q(mentor=user) | Q(mentee=user), status__in=["pending", "accepted"]).count(),
            "classmates": classmates.filter(class_q).count(),
            "invites": Invite.objects.filter(user=user, status="invited", session__cancelled_at__isnull=True).count()
                       + TestInvite.objects.filter(user=user, status__in=["invited", "started"]).count(),
        },
        "can_post_jobs": can_post_jobs(user),
        "audiences": AUDIENCES,
        "picks": tastes.picks(user),
        "ask_interests": not request.session.get("interests_asked") and not tastes.chosen(user),
        "all_interests": Interest.objects.filter(is_active=True),
        "nav_key": "home",
        **feed_context(request),
    }
    return render(request, "portal_home.html", context)


# ─────────────────────────────────────────────────────────────
# PROFILE
# ─────────────────────────────────────────────────────────────
def me(request):
    return render(request, "portal_profile.html", {"profile": _me(request), "own": True, "nav_key": "profile", "posts": _member_posts(request, request.user),
                                                   "photos": list(member_photos(request.user, request.user)[:PHOTO_STRIP + 1]),
                                                   "connections": len(Connection.connected_ids(request.user))})


PHOTO_STRIP = 9


def member_photos_page(request, public_id):
    """Every photo a member shared that you can see, as a grid, 24 a page."""
    user = get_object_or_404(User, public_id=public_id, is_active=True)
    if user != request.user and Block.between(user, request.user):
        raise Http404()
    page = Paginator(member_photos(request.user, user), 24).get_page(request.GET.get("page"))
    return render(request, "portal_photos.html", {"member": user, "own": user == request.user, "page": page, "items": page.object_list,
                                                  "nav_key": "profile" if user == request.user else "network"})


def can_post_jobs(user):
    return user.is_superuser or getattr(getattr(user, "profile", None), "posts_jobs", False)


def member_view(request, public_id):
    """The page a member ID card QR code opens. Only signed in members see it."""
    user = get_object_or_404(User, public_id=public_id, is_active=True)
    profile = get_object_or_404(Profile.objects.select_related("olevel_school", "alevel_school"), user=user)
    if user == request.user:
        return redirect("portal:me")
    if Block.objects.filter(blocker=user, blocked=request.user).exists():
        raise Http404()
    if Block.objects.filter(blocker=request.user, blocked=user).exists():
        return render(request, "portal_profile_blocked.html", {"profile": profile, "nav_key": "network"})
    try:
        ProfileView.objects.get_or_create(profile_user=user, viewer=request.user, day=timezone.localdate())
    except IntegrityError:
        pass
    profile.state = Connection.states(request.user, [user.pk]).get(user.pk, "none")
    locked = profile.private_profile and profile.state != "connected"
    asked = locked and Connection.objects.filter(from_user=request.user, to_user=user, asked_profile=True).exists()
    return render(request, "portal_profile.html", {"profile": profile, "own": False, "nav_key": "network", "locked": locked, "asked": asked, "reasons": REPORT_REASONS,
                                                   "posts": _member_posts(request, user), "photos": list(member_photos(request.user, user)[:PHOTO_STRIP + 1]),
                                                   "connections": len(Connection.connected_ids(user)), "offer": MentorOffer.objects.filter(mentor=user, is_open=True).first()})


def _member_posts(request, author):
    """The member's posts this viewer may see, newest first, like a wall."""
    from feed.models import Post
    from feed.views import annotated, decorate

    qs = Post.visible_to(request.user).filter(author=author, status="published")
    return decorate(list(annotated(request.user, qs)[:20]), request.user)


def search(request):
    """One search for people, posts, events, jobs and mentors."""
    from feed.views import decorate

    from .search import KINDS
    from .search import search as run

    q = (request.GET.get("q") or "").strip()[:80]
    kind = request.GET.get("kind", "all")
    kind = kind if kind in dict(KINDS) else "all"
    page = int(request.GET.get("page")) if request.GET.get("page", "").isdigit() else 1
    page = max(1, page)
    found = run(request.user, q, kind, limit=5 if kind == "all" else 20, page=page)
    more = found.pop("more", False) and kind != "all"
    if found.get("posts"):
        found["posts"] = decorate(found["posts"], request.user)
    total = sum(len(v) for v in found.values())
    return render(request, "portal_search.html", {"q": q, "kind": kind, "kinds": KINDS, "found": found, "total": total, "nav_key": "search",
                                                  "page": page, "more": more})


def profile_edit(request):
    profile = _me(request)
    form = ProfileForm(request.POST or None, request.FILES or None, instance=profile)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your profile is saved.")
        return redirect("portal:me")
    return render(request, "portal_form.html", {"form": form, "title": "Edit profile", "back": reverse("portal:me"), "nav_key": "profile", "multipart": True})


def account_settings(request):
    profile = _me(request)
    privacy = PrivacyForm(request.POST if request.POST.get("what") == "privacy" else None, instance=profile, prefix="p")
    password = ChangePasswordForm(request.user, request.POST if request.POST.get("what") == "password" else None, prefix="w")
    close = CloseAccountForm(request.user, request.POST if request.POST.get("what") == "close" else None, prefix="c")
    if request.method == "POST":
        what = request.POST.get("what")
        if what == "privacy" and privacy.is_valid():
            privacy.save()
            messages.success(request, "Settings saved.")
            return redirect("portal:settings")
        if what == "notes":
            values = {kind: {ch: request.POST.get(f"n-{kind}-{ch}") == "1" for ch, _ in note_prefs.CHANNELS} for kind, _l, _h in note_prefs.CATEGORIES}
            note_prefs.save(profile, values)
            messages.success(request, "Notification settings saved.")
            return redirect("portal:settings")
        if what == "password" and password.is_valid():
            request.user.set_password(password.cleaned_data["password1"])
            request.user.save()
            update_session_auth_hash(request, request.user)
            log(request, "changed", f"Member: {request.user}", "Password changed")
            messages.success(request, "Your password is changed.")
            return redirect("portal:settings")
        if what == "close" and close.is_valid():
            return _close_account(request)
    return render(request, "portal_settings.html", {"privacy": privacy, "password": password, "close": close, "nav_key": "profile",
                                                    "all_interests": Interest.objects.filter(is_active=True), "my_interests": tastes.chosen(request.user),
                                                    "note_rows": note_prefs.as_rows(profile), "note_channels": note_prefs.CHANNELS})


@require_POST
def interests(request):
    """Saves the interests a member picked, from settings or the card on the home page."""
    ids = [int(i) for i in request.POST.getlist("interest") if i.isdigit()][:30]
    tastes.set_chosen(request.user, ids)
    cache.delete(f"foryou:{request.user.pk}")
    if request.POST.get("from") == "home":
        request.session["interests_asked"] = True
    messages.success(request, "Your interests are saved. Your feed will show more of what you like.")
    back = request.POST.get("next", "")
    return redirect(back if back.startswith("/portal/") and "//" not in back else "portal:settings")


@require_POST
def interests_later(request):
    request.session["interests_asked"] = True
    return JsonResponse({"ok": True})


@require_POST
def tour_done(request):
    """The member closed the welcome tour or the update tour."""
    from profiles.tours import done

    which = request.POST.get("which", "")
    done(request.user.profile, "web" if which == "first" else "news" if which == "news" else "")
    return JsonResponse({"ok": True})


def _close_account(request):
    """Removes the sign in and personal details. Gift records stay without a name, as both app stores require."""
    user = request.user
    email = user.email
    log(request, "deleted", f"Member account {user.profile.member_id}", "Closed by the member")
    erase_member(user)
    logout(request)
    send_branded(email, "Your Alumni Connect account is closed", "member_closed", {})
    messages.success(request, "Your account is closed.")
    return redirect("website:home")


def my_card(request, kind):
    profile = _me(request)
    if not profile.member_id:
        raise Http404()
    name = f"{request.user.get_full_name()} {profile.member_id} ID card"
    if kind == "pdf":
        return pdf(card_pdf(profile), f"{name}.pdf")
    response = file_response(card_png(profile), f"{name}.png", "image/png")
    if request.GET.get("view"):
        response["Content-Disposition"] = "inline"
    return response


# ─────────────────────────────────────────────────────────────
# INSTALLABLE APP
# ─────────────────────────────────────────────────────────────
@cache_control(max_age=3600)
def manifest(request):
    site = SiteSettings.load()
    data = {
        "name": site.site_name,
        "short_name": site.site_name,
        "description": site.short_description,
        "id": "/portal/",
        "start_url": "/portal/home/",
        "scope": "/portal/",
        "display": "standalone",
        "background_color": "#FAF6F0",
        "theme_color": "#3D0A14",
        "icons": [
            {"src": static("img/icon-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": static("img/icon-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
    }
    return HttpResponse(json.dumps(data), content_type="application/manifest+json")


SERVICE_WORKER = """const CACHE='ac-portal-v3';const OFFLINE='/portal/offline/';
self.addEventListener('install',e=>{e.waitUntil(caches.open(CACHE).then(c=>c.addAll([OFFLINE,'%(css)s','%(js)s','%(icon)s'])).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(n=>n!==CACHE).map(n=>caches.delete(n)))).then(()=>self.clients.claim()))});
const keep=(r,res)=>{if(res&&res.ok){const c=res.clone();caches.open(CACHE).then(x=>x.put(r,c))}return res};
self.addEventListener('fetch',e=>{const r=e.request;if(r.method!=='GET')return;const u=new URL(r.url);if(u.origin!==location.origin)return;
if(r.mode==='navigate'){e.respondWith(fetch(r).catch(()=>caches.match(OFFLINE)));return}
const fixed=u.pathname.startsWith('/static/')||(u.pathname.startsWith('/media/')&&/[.]w[0-9]+[.]jpg$/.test(u.pathname));
if(fixed){e.respondWith(caches.match(r).then(hit=>hit||fetch(r).then(res=>keep(r,res))))}});
"""


def service_worker(request):
    body = SERVICE_WORKER % {"css": static("css/portal.css"), "js": static("js/portal.js"), "icon": static("img/icon-192.png")}
    response = HttpResponse(body, content_type="application/javascript")
    response["Service-Worker-Allowed"] = "/portal/"
    response["Cache-Control"] = "no-cache"
    return response


def offline(request):
    return render(request, "portal_offline.html")


def giving(request):
    """Open campaigns, the member's pledges with how to pay them, and their gifts."""
    from giving.models import Campaign, Donation, Pledge
    from siteconfig.models import BankAccount

    q = request.GET.get("q", "").strip()[:80]
    campaigns = match_list([c for c in Campaign.objects.filter(is_active=True) if not c.is_complete], q, lambda c: f"{c.title} {c.summary}")
    pledges = match_words(Pledge.objects.filter(user=request.user), q, "reference", "campaign__title").select_related("campaign").order_by("-created_at", "-pk")
    gifts = (match_words(Donation.objects.filter(user=request.user, status="paid"), q, "reference", "campaign__title")
             .select_related("campaign").order_by("-paid_at", "-pk"))
    return render(request, "portal_giving.html", {"campaigns": campaigns, "pledges": Paginator(pledges, 10).get_page(request.GET.get("ppage")),
                                                  "gifts": Paginator(gifts, 10).get_page(request.GET.get("gpage")), "q": q, "keep": keep(q=q), "nav_key": "home",
                                                  "banks": list(BankAccount.objects.filter(shown=True))})

