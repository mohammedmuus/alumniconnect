import hashlib

from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, parser_classes, permission_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny

from accounts.models import LoginCode, User
from accounts.security import note_failure
from audit.models import StaffDevice
from audit.utils import client_ip, log
from content.models import Story, Topic
from dashboard.forms import SetPasswordForm
from emails.utils import send_branded
from notifications.push import enabled as push_enabled
from portal.forms import JoinForm, find_member
from profiles.models import Profile, School
from siteconfig.models import AppControl, SecuritySettings, SiteSettings

from . import serial
from .base import fail, form_fail, limited, ok, text
from .tokens import end, end_all, pair, rotate, start_session

def public(view):
    """No sign in needed: config, schools, sign in, join and password reset."""
    return authentication_classes([])(permission_classes([AllowAny])(view))


def _device(request):
    return {"platform": text(request, "platform", 10), "device_name": text(request, "device_name", 80),
            "app_version": request.headers.get("X-App-Version", "")[:20]}


def _member(identifier):
    user = find_member(identifier)
    return user if user is not None and user.is_active and getattr(user, "profile", None) is not None and user.profile.member_id else None


def _send_code(user, purpose, subject, template="member_code"):
    _, code = LoginCode.issue(user, purpose=purpose)
    # The code leads the subject, so phones offer to copy it straight from the notification.
    send_branded(user.email, f"{code} is your Alumni Connect code", template, {"code": code, "name": user.first_name, "heading": subject})


def _signed_in(request, user, how):
    """Opens an app session. The first sign in on a new install sends a new sign in alert, later ones do not."""
    info = _device(request)
    session, refresh = start_session(user, request, **info)
    User.objects.filter(pk=user.pk).update(failed_logins=0, locked_until=None, last_login=timezone.now())
    log(request._request, "signed_in", "Member account", f"App, {how}", actor=user)
    install = text(request, "install_id", 64)
    if install:
        digest = hashlib.sha256(f"app:{install}".encode()).hexdigest()
        had = StaffDevice.objects.filter(user=user).exists()
        label = f"Alumni Connect app on {info['device_name'] or info['platform'] or 'a phone'}"[:120]
        _, created = StaffDevice.objects.get_or_create(user=user, token_hash=digest, defaults={"label": label})
        if created:
            if had and SecuritySettings.load().new_device_alert:
                send_branded(user.email, "New sign in to Alumni Connect", "staff_new_device", {"device": label, "when": timezone.localtime(), "ip": client_ip(request._request)})
    return ok({**pair(session, refresh), "user": serial.person(request, user)})


# ─────────────────────────────────────────────────────────────
# WHAT THE APP READS WHEN IT OPENS
# ─────────────────────────────────────────────────────────────
@api_view(["GET"])
@public
def config(request):
    site, control = SiteSettings.load(), AppControl.load()
    story = Story.objects.filter(is_published=True).exclude(photo="").first()
    return ok({
        "name": site.site_name, "min_android": control.min_android, "min_ios": control.min_ios, "banner": control.banner,
        "features": control.features, "home_layout": control.home_layout, "background_minutes": control.background_check_minutes,
        "support_whatsapp": control.support_whatsapp, "joining_open": site.joining_open, "email": site.email, "phone": site.phone,
        "play_link": site.play_link, "appstore_link": site.appstore_link, "appgallery_link": site.appgallery_link, "apk_link": site.apk_link,
        "version": control.version,
        "terms_url": request.build_absolute_uri(reverse("website:terms")), "privacy_url": request.build_absolute_uri(reverse("website:privacy")),
        "community_url": request.build_absolute_uri(reverse("website:community")), "delete_url": request.build_absolute_uri(reverse("website:delete_account")),
        "site_url": settings.SITE_URL,
        "google": bool(settings.GOOGLE_CLIENT_ID),
        # When the server can send pushes, the apps register for them and stop showing their own background checks.
        "push": push_enabled(),
        # The sign in screen shows the same photo and story as the portal's.
        "hero": serial.url(request, site.hero_image.url) if site.hero_image else "",
        "story": {"name": story.name, "subtitle": story.subtitle, "quote": story.quote, "photo": serial.url(request, story.photo.url)} if story else None,
    })


@api_view(["GET"])
@public
def choices(request):
    from dashboard.forms import year_choices

    return ok({
        "schools": [serial.school(request, s) for s in School.objects.filter(is_active=True)],
        "fields": [{"id": t.pk, "name": t.name} for t in Topic.objects.filter(kind="field")],
        "years": [int(v) for v, _ in year_choices() if str(v).isdigit()],
    })


# ─────────────────────────────────────────────────────────────
# SIGN IN
# A password sign in returns tokens at once. The emailed code is only
# for the One time code tab, joining and resetting a password.
# ─────────────────────────────────────────────────────────────
@api_view(["POST"])
@public
def signin(request):
    identifier, password = text(request, "identifier", 254), str(request.data.get("password", ""))[:128]
    if not identifier or not password:
        return fail("Enter your email or phone and your password.")
    if limited(request, "signin", 20, 900):
        return fail("Too many attempts. Please wait a few minutes.", 429)
    user = _member(identifier)
    if user is not None and user.is_locked():
        minutes = max(1, int((user.locked_until - timezone.now()).total_seconds() // 60) + 1)
        return fail(f"Too many wrong passwords. Try again in {minutes} minutes.", 423)
    if user is not None and user.check_password(password):
        return _signed_in(request, user, "password")
    note_failure(request._request, user, label="Member app sign in")
    return fail("The email, phone or password is not right.", 401)


@api_view(["POST"])
@public
def google_signin(request):
    """Sign in with a Google ID token from the app. Only for members who already have an account with that email."""
    from accounts import google

    if not google.enabled():
        return fail("Sign in with Google is not available.", 404)
    if limited(request, "google", 20, 900):
        return fail("Too many attempts. Please wait a few minutes.", 429)
    try:
        claims = google.verify_id_token(request.data.get("id_token"))
    except google.GoogleError as exc:
        note_failure(request._request, label="Member app Google sign in", block=False)
        return fail(str(exc), 401)
    user = google.member_for(claims)
    if user is None:
        return fail("No member account uses this Google email. Join first, or sign in with your password.", 404)
    if user.is_locked():
        return fail("This account is locked for a short time after wrong passwords. Try again later.", 423)
    return _signed_in(request, user, "Google")


@api_view(["POST"])
@public
def code_send(request):
    identifier = text(request, "identifier", 254)
    if limited(request, "code", 5, 900):
        return fail("Too many codes asked for. Please wait a few minutes.", 429)
    user = _member(identifier)
    if user is not None and not user.is_locked():
        _send_code(user, "member_login", "Your Alumni Connect sign in code")
    return ok(message="If the account exists, we sent a 6 digit code to its email. Check your spam folder too.")


@api_view(["POST"])
@public
def code_verify(request):
    identifier, code = text(request, "identifier", 254), text(request, "code", 6)
    if limited(request, "code-check", 15, 900):
        return fail("Too many attempts. Please wait a few minutes.", 429)
    user = _member(identifier)
    record = LoginCode.objects.filter(user=user, purpose="member_login", used_at__isnull=True).order_by("-created_at").first() if user else None
    if record and code.isdigit() and record.verify(code):
        return _signed_in(request, user, "emailed code")
    note_failure(request._request, label="Member app sign in code", block=False)
    return fail("That code is not right or has expired.", 401)


@api_view(["POST"])
@public
def refresh(request):
    session, raw = rotate(text(request, "refresh", 200), request)
    if session is None:
        return fail("Please sign in again.", 401)
    return ok(pair(session, raw))


@api_view(["POST"])
def signout(request):
    end(request.app_session, "signed out")
    log(request._request, "signed_out", "Member account", "App")
    return ok(message="Signed out.")


@api_view(["POST"])
def signout_everywhere(request):
    end_all(request.user, "signed out everywhere")
    log(request._request, "signed_out", "Member account", "App, every device")
    return ok(message="Signed out on every device.")


# ─────────────────────────────────────────────────────────────
# JOIN
# ─────────────────────────────────────────────────────────────
@api_view(["POST"])
@public
@parser_classes([MultiPartParser, FormParser, JSONParser])
def join(request):
    if not SiteSettings.load().joining_open:
        return fail("New accounts are not open right now. Please check again soon.", 403)
    if limited(request, "join", 8, 3600):
        return fail("Too many attempts. Please wait a little and try again.", 429)
    form = JoinForm(request.data, request.FILES)
    if not form.is_valid():
        return form_fail(form)
    data = form.cleaned_data
    with transaction.atomic():
        user = User.objects.create_user(email=data["email"], password=data["password"], first_name=data["first_name"].strip(),
                                        last_name=data["last_name"].strip(), phone=data["phone"], is_active=False)
        profile = Profile(user=user, olevel_school=data["olevel_school"], olevel_year=data["olevel_year"], alevel_school=data["alevel_school"],
                          alevel_year=data["alevel_year"], headline=data["headline"], workplace=data["workplace"], field=data["field"], city=data["city"],
                          country=data["country"], posts_jobs=data["posts_jobs"], mentors=data["mentors"],
                          source=text(request, "platform", 10) if text(request, "platform", 10) in ("android", "ios") else "android")
        if data.get("photo"):
            profile.photo = data["photo"]
        profile.save()
    _send_code(user, "verify", "Confirm your Alumni Connect account")
    log(request._request, "created", f"Member sign up: {user}", "App, waiting for email code", actor=user)
    return ok({"email": user.email}, "Enter the 6 digit code we sent to your email. Check your spam folder too.", 201)


def _pending_join(request):
    return User.objects.filter(email__iexact=text(request, "email", 254), is_active=False, profile__isnull=False, profile__member_id__isnull=True).first()


@api_view(["POST"])
@public
def join_verify(request):
    if limited(request, "join-code", 15, 900):
        return fail("Too many attempts. Please wait a few minutes.", 429)
    user = _pending_join(request)
    code = text(request, "code", 6)
    record = LoginCode.objects.filter(user=user, purpose="verify", used_at__isnull=True).order_by("-created_at").first() if user else None
    if not (record and code.isdigit() and record.verify(code)):
        note_failure(request._request, label="Join email code", block=False)
        return fail("That code is not right or has expired.", 401)
    with transaction.atomic():
        user.is_active = True
        user.save(update_fields=["is_active"])
        user.profile.save()
    profile = user.profile
    send_branded(user.email, "Welcome to Alumni Connect", "member_welcome", {"name": user.first_name, "member_id": profile.member_id, "link": settings.SITE_URL + reverse("portal:home")})
    log(request._request, "changed", f"Member: {user}", f"Email confirmed in the app. ID {profile.member_id}", actor=user)
    return _signed_in(request, user, "new account")


@api_view(["POST"])
@public
def join_resend(request):
    if limited(request, "join-resend", 3, 600):
        return fail("Wait a minute before asking for a new code.", 429)
    user = _pending_join(request)
    if user:
        _send_code(user, "verify", "Confirm your Alumni Connect account")
    return ok(message="We sent a new code.")


# ─────────────────────────────────────────────────────────────
# FORGOT PASSWORD
# A new password ends every app session and every other sign in.
# ─────────────────────────────────────────────────────────────
@api_view(["POST"])
@public
def forgot(request):
    if limited(request, "forgot", 5, 900):
        return fail("Too many attempts. Please wait a few minutes.", 429)
    user = _member(text(request, "identifier", 254))
    if user:
        _send_code(user, "reset", "Reset your Alumni Connect password")
    return ok(message="If the account exists, we sent a 6 digit code to its email. Check your spam folder too.")


@api_view(["POST"])
@public
def reset(request):
    if limited(request, "reset", 15, 900):
        return fail("Too many attempts. Please wait a few minutes.", 429)
    user = _member(text(request, "identifier", 254))
    form = SetPasswordForm(user or User(), request.data)
    if not form.is_valid():
        return form_fail(form)
    code = text(request, "code", 6)
    record = LoginCode.objects.filter(user=user, purpose="reset", used_at__isnull=True).order_by("-created_at").first() if user else None
    if not (record and code.isdigit() and record.verify(code)):
        note_failure(request._request, label="Password reset code", block=False)
        return fail("That code is not right or has expired.", 401)
    user.set_password(form.cleaned_data["password1"])
    user.failed_logins, user.locked_until = 0, None
    user.save()
    end_all(user, "password reset")
    log(request._request, "changed", f"Member: {user}", "Password reset in the app", actor=user)
    return ok(message="Your password is changed. Sign in with the new password.")
