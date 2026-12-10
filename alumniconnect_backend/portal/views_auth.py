import hashlib
import secrets
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.core.cache import cache
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from accounts.models import LoginCode, User
from accounts.security import note_failure
from alumniconnect.ratelimit import over_limit
from audit.models import StaffDevice
from audit.utils import client_ip, device_label, log
from content.models import Story
from emails.utils import send_branded
from profiles.models import Profile
from siteconfig.models import SecuritySettings, SiteSettings

from .forms import CodeForm, ForgotForm, JoinForm, SetPasswordForm, SignInForm, find_member

PENDING_SECONDS = 15 * 60
RESEND_SECONDS = 60
REMEMBER_DAYS = 30
DEVICE_COOKIE = "ac_member_device"


# ─────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────
def safe_next(request, value):
    if value and value.startswith(("/portal/", "/ticket/")) and url_has_allowed_host_and_scheme(value, {request.get_host()}, require_https=request.is_secure()):
        return value
    return reverse("portal:home")


def _auth_context(request, **extra):
    site = SiteSettings.load()
    story = Story.objects.filter(is_published=True).exclude(photo="").first()
    return {"hero_url": site.hero_image.url if site.hero_image else f"{settings.STATIC_URL}img/hero.webp", "story": story,
            "google_on": bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET), **extra}


def _send_code(user, purpose, subject, template="member_code"):
    _, code = LoginCode.issue(user, purpose=purpose)
    # The code leads the subject, so phones offer to copy it straight from the notification.
    send_branded(user.email, f"{code} is your Alumni Connect code", template, {"code": code, "name": user.first_name, "heading": subject})


def _set_pending(request, user, purpose, **extra):
    request.session["member_pending"] = {"uid": user.pk, "purpose": purpose, "at": time.time(), "sent": time.time(), **extra}


def _pending(request, purpose):
    data = request.session.get("member_pending")
    if not data or data.get("purpose") != purpose or time.time() - data.get("at", 0) > PENDING_SECONDS:
        return None, None
    return User.objects.filter(pk=data["uid"]).first(), data


def _too_many(request, key, limit, seconds):
    cache_key = f"rate:{key}:{client_ip(request) or 'unknown'}"
    count = cache.get(cache_key, 0)
    if count >= limit:
        return True
    cache.set(cache_key, count + 1, seconds)
    return False


def finish_member_login(request, user, remember, next_url):
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session.set_expiry(REMEMBER_DAYS * 86400 if remember else 0)
    User.objects.filter(pk=user.pk).update(failed_logins=0, locked_until=None)
    log(request, "signed_in", "Member account", "Remember this device" if remember else "", actor=user)
    response = redirect(next_url)
    raw = request.COOKIES.get(DEVICE_COOKIE, "")
    known = raw and StaffDevice.objects.filter(user=user, token_hash=hashlib.sha256(raw.encode()).hexdigest()).exists()
    if not known:
        had_devices = StaffDevice.objects.filter(user=user).exists()
        raw = secrets.token_urlsafe(32)
        StaffDevice.objects.create(user=user, token_hash=hashlib.sha256(raw.encode()).hexdigest(), label=device_label(request)[:120])
        response.set_cookie(DEVICE_COOKIE, raw, max_age=365 * 86400, httponly=True, samesite="Lax", secure=request.is_secure())
        if had_devices and SecuritySettings.load().new_device_alert:
            send_branded(user.email, "New sign in to Alumni Connect", "staff_new_device", {"device": device_label(request), "when": timezone.localtime(), "ip": client_ip(request)})
    return response


# ─────────────────────────────────────────────────────────────
# SIGN IN WITH GOOGLE
# For members who already have an account with that email.
# ─────────────────────────────────────────────────────────────
def _google_back_url():
    return settings.SITE_URL + reverse("portal:google_back")


@require_GET
def google_start(request):
    from accounts import google

    if not google.web_enabled():
        return redirect("portal:signin")
    if over_limit(f"google-web:{client_ip(request)}", 30, 900):
        messages.error(request, "Too many attempts. Please wait a few minutes.")
        return redirect("portal:signin")
    url = google.start_url(request, _google_back_url())
    request.session["google_next"] = safe_next(request, request.GET.get("next", ""))
    request.session["google_remember"] = request.GET.get("remember") == "1"
    return redirect(url)


@require_GET
def google_back(request):
    from accounts import google

    nxt = request.session.pop("google_next", reverse("portal:home"))
    remember = request.session.pop("google_remember", False)
    if not google.web_enabled() or request.GET.get("error"):
        if request.GET.get("error") and request.GET.get("error") != "access_denied":
            messages.error(request, "Google did not complete the sign in. Please try again.")
        return redirect("portal:signin")
    try:
        claims = google.finish(request, _google_back_url())
    except google.GoogleError as exc:
        note_failure(request, label="Member Google sign in", block=False)
        messages.error(request, str(exc))
        return redirect("portal:signin")
    user = google.member_for(claims)
    if user is None:
        messages.error(request, "No member account uses this Google email. Join first, or sign in with your password.")
        return redirect("portal:signin")
    if user.is_locked():
        messages.error(request, "This account is locked for a short time after wrong passwords. Try again later.")
        return redirect("portal:signin")
    return finish_member_login(request, user, remember, safe_next(request, nxt))


# ─────────────────────────────────────────────────────────────
# SIGN IN
# ─────────────────────────────────────────────────────────────
def signin(request):
    if request.user.is_authenticated and hasattr(request.user, "profile"):
        return redirect(safe_next(request, request.GET.get("next")))
    form = SignInForm(request.POST or None, initial={"method": "password"})
    next_url = request.POST.get("next") or request.GET.get("next", "")
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        user = find_member(data["identifier"])
        valid_member = user is not None and user.is_active and hasattr(user, "profile")
        if user is not None and user.is_locked():
            minutes = max(1, int((user.locked_until - timezone.now()).total_seconds() // 60) + 1)
            form.add_error(None, f"Too many wrong passwords. Try again in {minutes} minutes.")
        elif data["method"] == "code":
            if _too_many(request, "member-code", 5, 900):
                form.add_error(None, "Too many codes asked for. Please wait a few minutes.")
            else:
                if valid_member:
                    _send_code(user, "member_login", "Your Alumni Connect sign in code")
                    _set_pending(request, user, "member_login", remember=data["remember"], next=next_url)
                else:
                    request.session["member_pending"] = {"uid": 0, "purpose": "member_login", "at": time.time(), "sent": time.time()}
                return redirect("portal:code")
        elif valid_member and user.check_password(data["password"]):
            return finish_member_login(request, user, data["remember"], safe_next(request, next_url))
        else:
            note_failure(request, user if valid_member else None, label="Member sign in")
            form.add_error(None, "The email, phone or password is not right.")
    return render(request, "portal_auth.html", _auth_context(request, form=form, next=next_url, mode="in", join=JoinForm(), step=1))


def code_signin(request):
    data = request.session.get("member_pending") or {}
    if data.get("purpose") != "member_login" or time.time() - data.get("at", 0) > PENDING_SECONDS:
        messages.error(request, "Your sign in timed out. Please start again.")
        return redirect("portal:signin")
    user = User.objects.filter(pk=data.get("uid"), is_active=True).first()
    form = CodeForm(request.POST or None)
    if request.method == "POST" and request.POST.get("resend"):
        if time.time() - data.get("sent", 0) < RESEND_SECONDS:
            messages.error(request, "Wait a minute before asking for a new code.")
        elif user:
            _send_code(user, "member_login", "Your Alumni Connect sign in code")
            data["sent"] = time.time()
            request.session["member_pending"] = data
            messages.success(request, "We sent a new code.")
        return redirect("portal:code")
    if request.method == "POST" and form.is_valid():
        record = LoginCode.objects.filter(user=user, purpose="member_login", used_at__isnull=True).order_by("-created_at").first() if user else None
        if record and record.verify(form.cleaned_data["code"]):
            request.session.pop("member_pending", None)
            return finish_member_login(request, user, data.get("remember"), safe_next(request, data.get("next")))
        note_failure(request, label="Member sign in code", block=False)
        form.add_error("code", "That code is not right or has expired.")
    return render(request, "portal_code.html", _auth_context(request, form=form, title="Enter your code", lead="We sent a 6 digit code to your email if the account exists."))


@require_POST
def signout(request):
    if request.method != "POST":
        return redirect("portal:home")
    if request.user.is_authenticated:
        log(request, "signed_out", "Member account")
    logout(request)
    return redirect("website:home")


# ─────────────────────────────────────────────────────────────
# JOIN
# ─────────────────────────────────────────────────────────────
def join(request):
    if request.user.is_authenticated and hasattr(request.user, "profile"):
        return redirect("portal:home")
    site = SiteSettings.load()
    if not site.joining_open:
        return render(request, "portal_code.html", _auth_context(request, closed=True, title="Joining is closed", lead="New accounts are not open right now. Please check again soon."))
    form = JoinForm(request.POST or None, request.FILES or None)
    step = 1
    if request.method == "POST":
        if _too_many(request, "join", 8, 3600):
            form.add_error(None, "Too many attempts. Please wait a little and try again.")
        elif form.is_valid():
            data = form.cleaned_data
            with transaction.atomic():
                user = User.objects.create_user(email=data["email"], password=data["password"], first_name=data["first_name"].strip(),
                                                last_name=data["last_name"].strip(), phone=data["phone"], is_active=False)
                profile = Profile(user=user, olevel_school=data["olevel_school"], olevel_year=data["olevel_year"], alevel_school=data["alevel_school"],
                                  alevel_year=data["alevel_year"], headline=data["headline"], workplace=data["workplace"], field=data["field"], city=data["city"],
                                  country=data["country"], posts_jobs=data["posts_jobs"], mentors=data["mentors"], source="web")
                if data.get("photo"):
                    profile.photo = data["photo"]
                profile.save()
            _send_code(user, "verify", "Confirm your Alumni Connect account")
            _set_pending(request, user, "verify")
            log(request, "created", f"Member sign up: {user}", "Waiting for email code", actor=user)
            return redirect("portal:verify")
        step = form.first_step_with_errors()
    return render(request, "portal_auth.html", _auth_context(request, form=SignInForm(), join=form, mode="join", step=step))


def verify(request):
    user, data = _pending(request, "verify")
    if user is None:
        messages.error(request, "That step timed out. Sign in to get a new code.")
        return redirect("portal:signin")
    form = CodeForm(request.POST or None)
    if request.method == "POST" and request.POST.get("resend"):
        if time.time() - data.get("sent", 0) < RESEND_SECONDS:
            messages.error(request, "Wait a minute before asking for a new code.")
        else:
            _send_code(user, "verify", "Confirm your Alumni Connect account")
            data["sent"] = time.time()
            request.session["member_pending"] = data
            messages.success(request, "We sent a new code.")
        return redirect("portal:verify")
    if request.method == "POST" and form.is_valid():
        record = LoginCode.objects.filter(user=user, purpose="verify", used_at__isnull=True).order_by("-created_at").first()
        if record and record.verify(form.cleaned_data["code"]):
            with transaction.atomic():
                user.is_active = True
                user.save(update_fields=["is_active"])
                profile = user.profile
                profile.save()
            request.session.pop("member_pending", None)
            send_branded(user.email, "Welcome to Alumni Connect", "member_welcome", {"name": user.first_name, "member_id": profile.member_id, "link": settings.SITE_URL + reverse("portal:home")})
            log(request, "changed", f"Member: {user}", f"Email confirmed. ID {profile.member_id}", actor=user)
            messages.success(request, f"Welcome, {user.first_name}. Your member ID is {profile.member_id}.")
            return finish_member_login(request, user, False, reverse("portal:home"))
        note_failure(request, label="Join email code", block=False)
        form.add_error("code", "That code is not right or has expired.")
    return render(request, "portal_code.html", _auth_context(request, form=form, title="Check your email", lead=f"Enter the 6 digit code we sent to {user.email[:2]}***@{user.email.split('@')[-1]}."))


# ─────────────────────────────────────────────────────────────
# FORGOT PASSWORD
# ─────────────────────────────────────────────────────────────
def forgot(request):
    form = ForgotForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if not _too_many(request, "forgot", 5, 900):
            user = find_member(form.cleaned_data["identifier"])
            if user and user.is_active and hasattr(user, "profile"):
                _send_code(user, "reset", "Reset your Alumni Connect password")
                _set_pending(request, user, "reset")
            else:
                request.session["member_pending"] = {"uid": 0, "purpose": "reset", "at": time.time(), "sent": time.time()}
        return redirect("portal:reset")
    return render(request, "portal_code.html", _auth_context(request, form=form, forgot=True, title="Forgot password", lead="Enter the email or phone on your account. We will email you a code."))


def reset(request):
    data = request.session.get("member_pending") or {}
    if data.get("purpose") != "reset" or time.time() - data.get("at", 0) > PENDING_SECONDS:
        return redirect("portal:forgot")
    user = User.objects.filter(pk=data.get("uid"), is_active=True).first()
    form = CodeForm(request.POST or None)
    password_form = SetPasswordForm(user or User(), request.POST or None)
    if request.method == "POST":
        code_ok = form.is_valid()
        pw_ok = password_form.is_valid()
        if code_ok and pw_ok:
            record = LoginCode.objects.filter(user=user, purpose="reset", used_at__isnull=True).order_by("-created_at").first() if user else None
            if record and record.verify(form.cleaned_data["code"]):
                user.set_password(password_form.cleaned_data["password1"])
                user.failed_logins, user.locked_until = 0, None
                user.save()
                request.session.pop("member_pending", None)
                log(request, "changed", f"Member: {user}", "Password reset", actor=user)
                messages.success(request, "Your password is changed. Sign in with the new one.")
                return redirect("portal:signin")
            note_failure(request, label="Password reset code", block=False)
            form.add_error("code", "That code is not right or has expired.")
    return render(request, "portal_code.html", _auth_context(request, form=form, password_form=password_form, title="Set a new password", lead="Enter the code from your email and choose a new password."))
