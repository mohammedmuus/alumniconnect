import hmac
import io
import json
from datetime import timedelta

import qrcode
import qrcode.image.svg
from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.db.models import Count, Q
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from audit.utils import client_ip
from content.models import BlogPost, FeaturedProfile, Partner, Question, Story, Testimonial, Topic
from events.checkin import can_check, tally
from events.followup import thank
from events.models import Event, EventType, Registration
from giving import azampay, keys, selcom
from jobs.models import JOB_KINDS, Job
from mentoring.models import MentorOffer
from giving.forms import DonateForm, PledgeForm, PledgeProofForm, form_stamp
from giving.models import Campaign, Donation, Payment, Pledge
from giving.services import create_pledge, pledge_from_token, pledge_paid_link, proof_received, settle_payment, start_selcom
from profiles.models import Profile
from siteconfig import policies
from alumniconnect.ratelimit import over_limit
from emails.utils import send_branded
from siteconfig.models import AppControl, ContactMessage, SiteSettings

from .forms import ContactForm, contact_stamp

LIST_CAP = 60


def _safe_json(data):
    text = json.dumps(data, ensure_ascii=False)
    return mark_safe(text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


def _hero_url(site):
    return site.hero_image.url if site.hero_image else f"{settings.STATIC_URL}img/hero.webp"


def _qr_data_uri(url):
    """Small QR code as an inline SVG image."""
    if not url:
        return ""
    image = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=1)
    stream = io.BytesIO()
    image.save(stream)
    from base64 import b64encode
    return "data:image/svg+xml;base64," + b64encode(stream.getvalue()).decode()


def open_campaigns():
    return [c for c in Campaign.objects.filter(is_active=True) if not c.is_complete]


def site_closed(request):
    return render(request, "error.html", {"status": 503, "title": "Back soon", "text": "The site is closed for a short while. Please come back later."}, status=503)


# ─────────────────────────────────────────────────────────────
# HOME
# ─────────────────────────────────────────────────────────────
def home(request, contact_form=None):
    site = SiteSettings.load()
    if not site.site_open:
        return site_closed(request)
    now = timezone.now()
    events = list(
        Event.objects.filter(status="published", starts_at__gte=now - timedelta(hours=6))
        .select_related("event_type")
        .annotate(going=Count("registrations", filter=~Q(registrations__payment_status="failed")))
        .order_by("starts_at")[:LIST_CAP]
    )
    used_types = {e.event_type_id for e in events}
    stats = cache.get("home:stats")
    if stats is None:
        profiles = Profile.objects.filter(user__is_active=True)
        years = set(profiles.exclude(olevel_year=None).values_list("olevel_year", flat=True)) | set(profiles.filter(olevel_year=None).exclude(alevel_year=None).values_list("alevel_year", flat=True))
        stats = {
            "members": profiles.count(),
            "classes": len(years),
            "countries": profiles.exclude(country="").values("country").distinct().count(),
            "events": Event.objects.filter(status="published", starts_at__year=now.year).count(),
        }
        cache.set("home:stats", stats, 300)
    testimonials = list(Testimonial.objects.filter(is_published=True)[:LIST_CAP])
    decades = sorted({t.decade for t in testimonials})
    calendar = [
        {"d": timezone.localtime(e.starts_at).strftime("%Y-%m-%d"), "t": e.title, "h": timezone.localtime(e.starts_at).strftime("%H:%M"), "u": e.get_absolute_url()}
        for e in Event.objects.filter(status="published", starts_at__gte=now - timedelta(days=62), starts_at__lte=now + timedelta(days=400)).order_by("starts_at")[:300]
    ]
    partners = list(Partner.objects.filter(is_published=True))
    jobs = list(Job.for_website()[:LIST_CAP])
    mentors = list(MentorOffer.for_website()[:LIST_CAP])
    org = {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": site.organisation_name,
        "url": settings.SITE_URL,
        "logo": settings.SITE_URL + f"{settings.STATIC_URL}img/icon-512.png",
        "foundingDate": str(site.founded_year),
        "email": site.email,
        "address": site.address,
        "sameAs": [u for u in [site.facebook, site.instagram, site.linkedin, site.x, site.youtube, site.tiktok] if u],
    }
    faq = [{"@type": "Question", "name": q.question, "acceptedAnswer": {"@type": "Answer", "text": q.answer}} for q in Question.objects.filter(is_published=True)]
    graph = [org, {"@context": "https://schema.org", "@type": "WebSite", "name": site.site_name, "url": settings.SITE_URL}]
    if faq:
        graph.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": faq})
    app_links = [
        (label, url, _qr_data_uri(url))
        for label, url in [("Google Play", site.play_link), ("App Store", site.appstore_link), ("AppGallery", site.appgallery_link), ("Android APK", site.apk_link)]
        if url
    ]
    context = {
        "hero_url": _hero_url(site),
        "featured": FeaturedProfile.objects.filter(is_published=True)[:8],
        "stats": stats,
        "partners": partners,
        "marquee_rounds": range(max(2, 8 // max(len(partners), 1))) if partners else [],
        "events": events,
        "event_types": EventType.objects.filter(pk__in=used_types),
        "jobs": jobs,
        "job_kinds": [k for k in JOB_KINDS if k[0] in {j.kind for j in jobs}],
        "mentors": mentors,
        "mentor_topics": sorted({t for m in mentors for t in m.topic_list})[:10],
        "stories": Story.objects.filter(is_published=True).select_related("topic")[:LIST_CAP],
        "story_topics": Topic.objects.filter(kind="story", story__is_published=True).distinct(),
        "campaigns": open_campaigns(),
        "app": AppControl.load(),
        "app_links": app_links,
        "questions": Question.objects.filter(is_published=True),
        "testimonials": testimonials,
        "decades": decades,
        "posts": BlogPost.objects.filter(is_published=True, published_at__lte=now).select_related("topic")[:LIST_CAP],
        "blog_topics": Topic.objects.filter(kind="blog", blogpost__is_published=True).distinct(),
        "calendar": calendar,
        "json_ld": _safe_json(graph),
        "contact_form": contact_form or ContactForm(),
        "contact_stamp": contact_stamp(),
    }
    return render(request, "home.html", context)


# ─────────────────────────────────────────────────────────────
# CONTACT FORM
# The team gets the message by email with reply-to set to the sender,
# the sender gets a short note that it arrived, and it is kept for the
# Messages page in management.
# ─────────────────────────────────────────────────────────────
def contact(request):
    home_url = reverse("website:home") + "#contact"
    if request.method != "POST":
        return redirect(home_url)
    if not SiteSettings.load().site_open:
        return site_closed(request)
    if over_limit(f"contact:{client_ip(request)}", 5, 3600):
        messages.error(request, "Too many messages. Please wait a little and try again.")
        return redirect(home_url)
    form = ContactForm(request.POST)
    if not form.is_valid():
        return home(request, contact_form=form)
    data = form.cleaned_data
    m = ContactMessage.objects.create(name=data["name"], email=data["email"], phone=data["phone"], subject=data["subject"], message=data["message"])
    site = SiteSettings.load()
    if site.email:
        send_branded(site.email, f"Website message from {m.name}", "contact_team", {"m": m}, reply_to=m.email)
    send_branded(m.email, "We received your message", "contact_received", {"m": m})
    messages.success(request, "Thank you. Your message was sent and we will reply soon.")
    return redirect(home_url)


# ─────────────────────────────────────────────────────────────
# EVENTS AND BLOG
# ─────────────────────────────────────────────────────────────
def event_detail(request, slug):
    event = get_object_or_404(Event.objects.select_related("event_type"), slug=slug, status="published")
    return render(request, "event_detail.html", {"event": event, "hero_url": _hero_url(SiteSettings.load())})


def blog_detail(request, slug):
    post = get_object_or_404(BlogPost.objects.select_related("topic"), slug=slug, is_published=True, published_at__lte=timezone.now())
    more = BlogPost.objects.filter(is_published=True, published_at__lte=timezone.now()).exclude(pk=post.pk)[:3]
    return render(request, "blog_detail.html", {"post": post, "more": more})


# ─────────────────────────────────────────────────────────────
# GIVING
# ─────────────────────────────────────────────────────────────
def _too_many(request, key, limit, seconds):
    ip = client_ip(request) or "unknown"
    cache_key = f"rate:{key}:{ip}"
    count = cache.get(cache_key, 0)
    if count >= limit:
        return True
    cache.set(cache_key, count + 1, seconds)
    return False


def _pledge_initial(request):
    user = request.user
    if user.is_authenticated and not user.is_staff:
        return {"name": user.get_full_name(), "email": user.email, "phone": user.phone, "amount": 50000}
    return {"amount": 50000}


def campaign_detail(request, slug):
    """Give now by mobile money, or pledge now and pay later at the office, by bank or by mobile money."""
    campaign = get_object_or_404(Campaign, slug=slug, is_active=True)
    available = (azampay.payments_available() or selcom.available()) and not campaign.is_complete
    mode = "pledge" if request.GET.get("way") == "pledge" or request.POST.get("way") == "pledge" else "give"
    form = DonateForm(initial={"amount": 20000})
    pledge_form = PledgeForm(initial=_pledge_initial(request))
    ctx = {"campaign": campaign, "available": available, "stamp": form_stamp(), "test_mode": azampay.test_mode(), "mode": mode,
           "mobile_on": azampay.payments_available(), "selcom_on": selcom.available()}
    if request.method == "POST" and mode == "pledge" and not campaign.is_complete:
        pledge_form = PledgeForm(request.POST)
        if _too_many(request, "pledge", 10, 3600):
            messages.error(request, "Too many attempts. Please wait a little and try again.")
            return redirect(f"{campaign.get_absolute_url()}?way=pledge")
        if pledge_form.is_valid():
            pledge = create_pledge(campaign, request.user, pledge_form.cleaned_data)
            request.session["pledges"] = (request.session.get("pledges", []) + [str(pledge.pk)])[-20:]
            return redirect("website:pledge_done", pk=pledge.pk)
    elif request.method == "POST":
        if not available:
            return redirect(campaign.get_absolute_url())
        form = DonateForm(request.POST)
        if _too_many(request, "donate", 10, 3600):
            messages.error(request, "Too many attempts. Please wait a little and try again.")
            return redirect(campaign.get_absolute_url())
        if form.is_valid():
            data = form.cleaned_data
            user = request.user if request.user.is_authenticated else None
            by_selcom = data.get("pay_by") == "selcom" and selcom.available()
            if not by_selcom and not azampay.payments_available():
                form.add_error("pay_by", "Mobile money prompts are not open right now. Choose card or mobile money on Selcom.")
                return render(request, "campaign_detail.html", {**ctx, "form": form, "pledge_form": pledge_form})
            donation = Donation.objects.create(
                campaign=campaign, user=user, name=data["name"], email=data["email"], phone=data["phone"],
                amount=data["amount"], anonymous=data["anonymous"], method="selcom" if by_selcom else "azampay",
            )
            payment = Payment.objects.create(purpose="donation", donation=donation, amount=donation.amount, phone=data["phone"],
                                             provider="" if by_selcom else data["provider"], gateway="selcom" if by_selcom else "azampay")
            request.session["payments"] = (request.session.get("payments", []) + [str(payment.pk)])[-20:]
            if by_selcom:
                try:
                    return redirect(start_selcom(payment, data["name"], data["email"], data["phone"], f"Gift to {campaign.title}"))
                except selcom.SelcomError as exc:
                    settle_payment(payment.pk, False, message=str(exc))
                    form.add_error(None, str(exc))
                    return render(request, "campaign_detail.html", {**ctx, "form": form, "pledge_form": pledge_form})
            if not azampay.test_mode():
                try:
                    payment.provider_reference = azampay.mno_checkout(payment)
                    payment.save(update_fields=["provider_reference"])
                except azampay.AzamPayError as exc:
                    settle_payment(payment.pk, False, message=str(exc))
                    form.add_error(None, str(exc))
                    return render(request, "campaign_detail.html", {**ctx, "form": form, "pledge_form": pledge_form})
            request.session.setdefault("payments", [])
            request.session["payments"] = (request.session["payments"] + [str(payment.pk)])[-20:]
            return redirect("website:payment_status", pk=payment.pk)
    return render(request, "campaign_detail.html", {**ctx, "form": form, "pledge_form": pledge_form})


def pledge_done(request, pk):
    if str(pk) not in request.session.get("pledges", []):
        raise Http404()
    pledge = get_object_or_404(Pledge.objects.select_related("campaign"), pk=pk)
    return render(request, "pledge_done.html", {"pledge": pledge, "paid_link": pledge_paid_link(pledge) if pledge.channel != "office" else ""})


def pledge_paid(request, token):
    """The "I have paid" link from pledge emails: the member sends proof of a bank or mobile money payment."""
    pledge = pledge_from_token(token)
    if pledge is None:
        return render(request, "pledge_paid.html", {"error": "This link has expired. Reply to any of our emails and we will help."}, status=404)
    if pledge.status != "open" or pledge.channel == "office":
        return render(request, "pledge_paid.html", {"pledge": pledge, "closed": True})
    form = PledgeProofForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
        if over_limit(f"pledge-proof:{client_ip(request)}", 10, 3600):
            messages.error(request, "Too many tries. Please wait a little and try again.")
            return redirect(request.path)
        if form.is_valid():
            if pledge.proof:
                pledge.proof.delete(save=False)
            pledge.proof = form.cleaned_data["proof"]
            pledge.proof_note = form.cleaned_data["note"]
            pledge.proof_at = timezone.now()
            pledge.save(update_fields=["proof", "proof_note", "proof_at"])
            proof_received(pledge)
            return render(request, "pledge_paid.html", {"pledge": pledge, "sent": True})
    return render(request, "pledge_paid.html", {"pledge": pledge, "form": form})


def _own_payment(request, pk):
    """The visitor's own payment: started in this browser, or made by the signed in member."""
    payment = get_object_or_404(Payment.objects.select_related("donation__campaign", "registration__event"), pk=pk)
    user = request.user if request.user.is_authenticated else None
    mine = user is not None and ((payment.donation and payment.donation.user_id == user.pk) or (payment.registration and payment.registration.user_id == user.pk))
    if str(pk) not in request.session.get("payments", []) and not mine:
        raise Http404()
    return payment


def payment_status(request, pk):
    payment = selcom.check(_own_payment(request, pk))
    test = selcom.test_mode() if payment.gateway == "selcom" else azampay.test_mode()
    return render(request, "payment_status.html", {"payment": payment, "test_mode": test})


@require_GET
def payment_status_json(request, pk):
    payment = selcom.check(_own_payment(request, pk))
    return JsonResponse({"status": payment.status})


def selcom_return(request, pk):
    """Where Selcom sends the member back. The status comes from Selcom itself, then the right page opens."""
    payment = selcom.check(_own_payment(request, pk))
    if payment.registration_id and payment.status == "paid":
        return redirect("portal:ticket", slug=payment.registration.event.slug)
    return redirect("website:payment_status", pk=payment.pk)


@csrf_exempt
@require_POST
def selcom_webhook(request, token):
    """Selcom tells us an order changed. We ask Selcom for the order's status rather than trusting this message."""
    if not keys.get("SELCOM_WEBHOOK_TOKEN") or not hmac.compare_digest(token, keys.get("SELCOM_WEBHOOK_TOKEN")):
        raise Http404()
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return HttpResponseBadRequest("Invalid body")
    payment = Payment.objects.filter(external_id=str(data.get("order_id", ""))[:40], gateway="selcom").first()
    if payment is None:
        return JsonResponse({"ok": False}, status=404)
    selcom.check(payment)
    return JsonResponse({"ok": True})


@require_POST
def payment_test_complete(request, pk):
    """Development only: finishes a payment the way the payment service would."""
    payment = _own_payment(request, pk)
    if not (selcom.test_mode() if payment.gateway == "selcom" else azampay.test_mode()):
        raise Http404()
    success = request.POST.get("result") == "paid"
    settle_payment(payment.pk, success, provider_reference="TEST" + payment.external_id[-8:], message="Test checkout", amount=payment.amount if success else None)
    return redirect("website:payment_status", pk=payment.pk)


@csrf_exempt
@require_POST
def azampay_callback(request, token):
    if not keys.get("AZAMPAY_CALLBACK_TOKEN") or not hmac.compare_digest(token, keys.get("AZAMPAY_CALLBACK_TOKEN")):
        raise Http404()
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return HttpResponseBadRequest("Invalid body")
    payment = Payment.objects.filter(external_id=str(data.get("utilityref", ""))[:40]).first()
    if payment is None:
        return JsonResponse({"ok": False}, status=404)
    status = str(data.get("transactionstatus", "")).lower()
    settle_payment(
        payment.pk, status == "success",
        provider_reference=str(data.get("reference") or data.get("fspReferenceId") or ""),
        message=str(data.get("message") or ""), raw=data, amount=data.get("amount"),
    )
    return JsonResponse({"ok": True})


# ─────────────────────────────────────────────────────────────
# PAGES AND MACHINE FILES
# ─────────────────────────────────────────────────────────────
POLICY_PAGES = [("website:privacy", "Privacy"), ("website:terms", "Terms"), ("website:community", "Community rules"),
                ("website:child_safety", "Child safety"), ("website:delete_account", "Delete your account")]


def _policy(request, field, title):
    """Policy pages, written and changed by staff in Site settings, Policy pages."""
    site = SiteSettings.load()
    text = getattr(site, field) or policies.DEFAULTS[field]
    body = policies.render(policies.fill(text, site, request.build_absolute_uri("/")))
    return render(request, "policies/base.html", {"title": title, "body": body, "policy_pages": POLICY_PAGES, "updated": site.updated_at})


def privacy(request):
    return _policy(request, "privacy_text", "Privacy policy")


def terms(request):
    return _policy(request, "terms_text", "Terms of use")


def community(request):
    return _policy(request, "community_text", "Community rules")


def child_safety(request):
    return _policy(request, "child_safety_text", "Child safety standards")


def delete_account(request):
    return _policy(request, "deletion_text", "Delete your account")


def robots_txt(request):
    lines = ["User-agent: *", "Allow: /", ""]
    for bot in ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "PerplexityBot", "Google-Extended", "Applebot-Extended", "CCBot", "Bingbot"]:
        lines += [f"User-agent: {bot}", "Allow: /", ""]
    lines.append(f"Sitemap: {settings.SITE_URL}{reverse('website:sitemap')}")
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain")


def sitemap_xml(request):
    base = settings.SITE_URL
    urls = [(base + "/", timezone.now())] + [(base + reverse(name), None) for name, _ in POLICY_PAGES]
    urls += [(base + e.get_absolute_url(), e.updated_at) for e in Event.objects.filter(status="published")]
    urls += [(base + p.get_absolute_url(), p.published_at) for p in BlogPost.objects.filter(is_published=True, published_at__lte=timezone.now())]
    urls += [(base + c.get_absolute_url(), c.created_at) for c in Campaign.objects.filter(is_active=True)]
    body = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, mod in urls:
        body.append(f"<url><loc>{loc}</loc>" + (f"<lastmod>{mod.date().isoformat()}</lastmod>" if mod else "") + "</url>")
    body.append("</urlset>")
    return HttpResponse("".join(body), content_type="application/xml")


def llms_txt(request):
    site = SiteSettings.load()
    text = f"# {site.site_name}\n\n> {site.short_description}\n\nMembers find classmates, go to events, share jobs, offer mentoring and give to campaigns.\n\n- Home: {settings.SITE_URL}/\n- Contact: {site.email}\n"
    return HttpResponse(text, content_type="text/plain")


def security_txt(request):
    site = SiteSettings.load()
    expires = (timezone.now() + timedelta(days=365)).strftime("%Y-%m-%dT00:00:00Z")
    return HttpResponse(f"Contact: mailto:{site.email}\nExpires: {expires}\nPreferred-Languages: en\n", content_type="text/plain")


# ─────────────────────────────────────────────────────────────
# ERROR PAGES
# ─────────────────────────────────────────────────────────────
def _error(request, status, title, text):
    if request.path.startswith("/api/"):
        from django.http import JsonResponse

        return JsonResponse({"ok": False, "error": text}, status=status)
    return render(request, "error.html", {"status": status, "title": title, "text": text}, status=status)


def error_400(request, exception=None):
    return _error(request, 400, "Something went wrong", "The request could not be read. Please go back and try again.")


def error_403(request, exception=None):
    return _error(request, 403, "Not allowed", "You do not have access to this page.")


def error_404(request, exception=None):
    return _error(request, 404, "Page not found", "The page you are looking for is not here.")


def error_500(request):
    return _error(request, 500, "Something went wrong", "We could not load this page. Please try again in a moment.")


def csrf_failure(request, reason=""):
    return _error(request, 403, "Please try that again", "The form expired. Go back, reload the page and send it again.")


# Another project run earlier on this address may have left its own service
# worker at /sw.js. Browsers keep asking for it; this one removes itself and
# the old caches so stale pages from that project never show here.
RETIRED_WORKER = """self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(n=>!n.startsWith('ac-portal')).map(n=>caches.delete(n)))).then(()=>self.registration.unregister()))});
"""


def retired_worker(request):
    response = HttpResponse(RETIRED_WORKER, content_type="application/javascript")
    response["Cache-Control"] = "no-cache"
    return response


# ─────────────────────────────────────────────────────────────
# TICKET CHECK AT THE DOOR
# The QR on every ticket opens this page. Only a superadmin or a class
# representative of the ticket holder's class can see or change it.
# ─────────────────────────────────────────────────────────────
def ticket_check(request, code):
    """
    Served twice: at /ticket/ for class representatives signed in to the
    member portal, and under the management path for admins, because each
    area keeps its own session cookie.
    """
    code = (code or "").strip().upper()[:12]
    if not request.user.is_authenticated:
        nxt = request.get_full_path()
        return render(request, "ticket_check.html", {"signin": True, "member_signin": f"{reverse('portal:signin')}?next={nxt}",
                                                     "staff_signin": reverse("dashboard:ticket_check", args=[code])})
    if over_limit(f"ticket:{request.user.pk}", 300, 3600):
        return render(request, "ticket_check.html", {"error": "Too many tickets checked in a short time. Please wait a little."}, status=429)
    reg = Registration.objects.select_related("event__event_type", "user__profile").filter(ticket_code=code).first()
    if reg is None:
        return render(request, "ticket_check.html", {"error": "This ticket was not found. Check the code and try again."}, status=404)
    if not can_check(request.user, reg):
        return render(request, "ticket_check.html", {"error": "Only an alumni superadmin or a class representative of this member's class can check this ticket."}, status=403)
    statuses = reg.event.event_type.status_list
    if request.method == "POST":
        new = request.POST.get("status", "")
        if new in statuses and new != reg.status:
            old = reg.status
            reg.status = new
            reg.save(update_fields=["status", "updated_at"])
            thank(reg)
            from audit.utils import log
            log(request, "changed", f"Registration {reg.ticket_code}", f"{reg.event.title}: {old} to {new}, checked at the door")
            messages.success(request, f"{reg.name} is now {new}.")
        return redirect(request.path)
    final = reg.event.event_type.done_status
    return render(request, "ticket_check.html", {"reg": reg, "event": reg.event, "statuses": statuses, "final": final, "done": reg.status == final,
                                                 "tally": tally(reg.event), "unpaid": reg.event.is_paid and reg.payment_status != "paid"})
