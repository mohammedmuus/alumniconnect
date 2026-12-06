import json

from django.conf import settings
from django.contrib import messages
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.db.models import Count, Q
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import AREAS, StaffGroup, User
from alumniconnect.branding import build_workbook
from audit.middleware import blocked_ips
from audit.models import ACTION_KINDS, AuditLog, BlockedAddress, StaffSession
from audit.utils import log
from emails.utils import send_branded
from siteconfig import backups as backup_files
from siteconfig.models import FEATURES, HOME_BLOCKS, AppControl, Backup, BankAccount, SecuritySettings, SiteSettings

from .access import excel, paginate, staff_can, super_only
from .forms import AppControlForm, BankAccountForm, BlockAddressForm, SecuritySettingsForm, SiteSettingsForm, StaffGroupForm, StaffUserForm
from .views_auth import password_link
from .views_events import _date


# ─────────────────────────────────────────────────────────────
# APP CONTROL
# ─────────────────────────────────────────────────────────────
@staff_can("app")
def app_control(request):
    app = AppControl.load()
    form = AppControlForm(request.POST or None, instance=app)
    if request.method == "POST":
        if not request.user.can("app", "change"):
            return render(request, "denied.html", status=403)
        order = [label for label in request.POST.getlist("block") if label in HOME_BLOCKS]
        order += [label for label in HOME_BLOCKS if label not in order]
        shown = set(request.POST.getlist("block_on"))
        if form.is_valid():
            app = form.save(commit=False)
            app.home_layout = [{"label": label, "on": label in shown} for label in order]
            app.features = {label: label in request.POST.getlist("feature") for label in FEATURES}
            app.version += 1
            if {"news_title", "news_steps"} & set(form.changed_data) and app.news_steps.strip():
                app.news_version += 1
            app.save()
            log(request, "changed", "App control", f"Published version {app.version}")
            messages.success(request, "Changes published. The apps pick them up the next time they open.")
            return redirect("dashboard:app_control")
    layout = app.home_layout + [{"label": label, "on": False} for label in HOME_BLOCKS if label not in [b["label"] for b in app.home_layout]]
    features = [(label, app.features.get(label, True)) for label in FEATURES]
    return render(request, "app_control.html", {"form": form, "layout": layout, "features": features, "app": app})


# ─────────────────────────────────────────────────────────────
# SITE SETTINGS
# ─────────────────────────────────────────────────────────────
@staff_can("site")
def site_settings(request):
    site = SiteSettings.load()
    form = SiteSettingsForm(request.POST or None, request.FILES or None, instance=site)
    if request.method == "POST":
        if not request.user.can("site", "change"):
            return render(request, "denied.html", status=403)
        if form.is_valid():
            changed = ", ".join(form.changed_data[:6]) or "nothing"
            form.save()
            cache.delete("home:stats")
            log(request, "changed", "Site settings", f"Changed {changed}")
            messages.success(request, "Site settings saved.")
            return redirect("dashboard:site_settings")
        messages.error(request, "Some fields need attention.")
    return render(request, "site_settings.html", {"form": form})


# ─────────────────────────────────────────────────────────────
# PAYMENT GATEWAY KEYS
# Super admins only. Secrets are written, never read back.
# ─────────────────────────────────────────────────────────────
def payment_keys(request):
    from django.conf import settings as conf
    from django.urls import reverse

    from dashboard.forms import PaymentKeysForm
    from siteconfig.models import PaymentKeys

    if not request.user.is_superuser:
        return render(request, "denied.html", status=403)
    keys = PaymentKeys.load()
    form = PaymentKeysForm(request.POST or None, instance=keys)
    if request.method == "POST":
        if form.is_valid():
            obj = form.save(commit=False)
            obj.updated_by = request.user
            obj.save()
            log(request, "changed", "Payment keys", f"AzamPay {obj.get_azampay_mode_display()}, Selcom {obj.get_selcom_mode_display()}")
            messages.success(request, "Payment settings saved.")
            return redirect("dashboard:payment_keys")
        messages.error(request, "Some fields need attention.")
    from giving import keys as reader

    azam_token, selcom_token = reader.get("AZAMPAY_CALLBACK_TOKEN"), reader.get("SELCOM_WEBHOOK_TOKEN")
    links = {
        "azampay": conf.SITE_URL + reverse("website:azampay_callback", args=[azam_token]) if azam_token else "",
        "selcom": conf.SITE_URL + reverse("website:selcom_webhook", args=[selcom_token]) if selcom_token else "",
    }
    from giving import azampay, selcom

    return render(request, "payment_keys.html", {"form": form, "keys": keys, "links": links,
                                                 "azampay_on": azampay.payments_available(), "selcom_on": selcom.available(),
                                                 "azampay_sandbox": reader.get("AZAMPAY_SANDBOX")})


# ─────────────────────────────────────────────────────────────
# BANK ACCOUNTS FOR PLEDGES
# Managed by whoever can change Site settings.
# ─────────────────────────────────────────────────────────────
@staff_can("site")
def bank_accounts(request):
    return render(request, "bank_accounts.html", {"accounts": BankAccount.objects.all(), "can_change": request.user.can("site", "change")})


@staff_can("site", "change")
def bank_account_edit(request, pk=None):
    account = get_object_or_404(BankAccount, pk=pk) if pk else None
    form = BankAccountForm(request.POST or None, instance=account)
    if request.method == "POST" and form.is_valid():
        account = form.save()
        log(request, "changed" if pk else "created", f"Bank account: {account.bank_name}", f"{account.currency}, {'shown' if account.shown else 'hidden'}")
        messages.success(request, f"{account.bank_name} saved.")
        return redirect("dashboard:bank_accounts")
    return render(request, "form_page.html", {"form": form, "title": f"Edit {account.bank_name}" if account else "New bank account", "back": "dashboard:bank_accounts",
                                              "crumb": "Bank accounts", "delete_url": reverse("dashboard:bank_account_delete", args=[account.pk]) if account else "",
                                              "note": "Accounts switched on show in pledge emails, on the pledge page, in the portal and in the app."})


@staff_can("site", "change")
@require_POST
def bank_account_delete(request, pk):
    account = get_object_or_404(BankAccount, pk=pk)
    log(request, "deleted", f"Bank account: {account.bank_name}", account.currency)
    account.delete()
    messages.success(request, f"{account.bank_name} removed.")
    return redirect("dashboard:bank_accounts")


# ─────────────────────────────────────────────────────────────
# STAFF USERS AND GROUPS
# ─────────────────────────────────────────────────────────────
@staff_can("staff")
def staff_users(request):
    users = User.objects.filter(is_staff=True).select_related("staff_group").annotate(live=Count("staff_sessions")).order_by("-is_active", "first_name")
    groups = StaffGroup.objects.annotate(n=Count("users", filter=Q(users__is_staff=True)))
    return render(request, "staff.html", {"users": users, "groups": groups, "tab": request.GET.get("tab", "users"), "areas": AREAS})


def _guard_super(request, user):
    """Only a super admin may change another super admin."""
    return user.is_superuser and not request.user.is_superuser


@staff_can("staff", "change")
def staff_user_edit(request, pk=None):
    user = get_object_or_404(User, pk=pk, is_staff=True) if pk else None
    if user is None and not request.user.can("staff", "add"):
        return render(request, "denied.html", status=403)
    if user and _guard_super(request, user):
        return render(request, "denied.html", status=403)
    form = StaffUserForm(request.POST or None, instance=user, can_make_super=request.user.is_superuser)
    if request.method == "POST" and form.is_valid():
        created = user is None
        user = form.save(commit=False)
        if created:
            user.is_staff, user.is_active = True, True
            user.set_unusable_password()
        if user.pk == request.user.pk:
            user.is_superuser = request.user.is_superuser
        user.save()
        if created:
            send_branded(user.email, "Your Alumni Connect management account", "staff_welcome", {"user": user, "link": password_link(user), "new": True})
            messages.success(request, f"{user} was added. We emailed a link to set a password.")
        else:
            messages.success(request, f"{user} saved.")
        log(request, "created" if created else "changed", f"Staff account: {user}", f"Group {user.staff_group or 'Super admin'}")
        return redirect("dashboard:staff")
    return render(request, "form_page.html", {"form": form, "title": f"Edit {user}" if user else "Add staff user", "back": "dashboard:staff", "crumb": "Users and groups",
                                              "note": "" if user else "They get an email with a link to set their own password."})


@staff_can("staff", "change")
@require_POST
def staff_user_action(request, pk):
    user = get_object_or_404(User, pk=pk, is_staff=True)
    action = request.POST.get("action")
    if user.pk == request.user.pk or _guard_super(request, user):
        messages.error(request, "You cannot change this account from here.")
        return redirect("dashboard:staff")
    if action == "reset":
        send_branded(user.email, "Set a new Alumni Connect password", "staff_welcome", {"user": user, "link": password_link(user), "new": False})
        log(request, "sent", f"Staff account: {user}", "Password link")
        messages.success(request, f"Password link sent to {user.email}.")
    elif action in ("disable", "enable"):
        user.is_active = action == "enable"
        user.save(update_fields=["is_active"])
        if not user.is_active:
            _end_sessions(StaffSession.objects.filter(user=user))
        log(request, "changed", f"Staff account: {user}", "Enabled" if user.is_active else "Disabled")
        messages.success(request, f"{user} is {'enabled' if user.is_active else 'disabled'}.")
    return redirect("dashboard:staff")


@staff_can("staff", "change")
def staff_group_edit(request, pk=None):
    group = get_object_or_404(StaffGroup, pk=pk) if pk else None
    form = StaffGroupForm(request.POST or None, instance=group)
    if request.method == "POST" and form.is_valid():
        group = form.save()
        log(request, "changed" if pk else "created", f"Staff group: {group}", json.dumps(group.perms)[:380])
        messages.success(request, f"{group} saved.")
        return redirect(f"{reverse('dashboard:staff')}?tab=groups")
    return render(request, "group_form.html", {"form": form, "group": group})


# ─────────────────────────────────────────────────────────────
# SECURITY
# ─────────────────────────────────────────────────────────────
def _end_sessions(records):
    keys = list(records.values_list("session_key", flat=True))
    Session.objects.filter(session_key__in=keys).delete()
    for key in keys:
        cache.delete(f"django.contrib.sessions.cached_db{key}")
    records.delete()


@staff_can("security")
def security(request):
    settings_obj = SecuritySettings.load()
    form = SecuritySettingsForm(request.POST or None, instance=settings_obj, prefix="s")
    block_form = BlockAddressForm(request.POST or None, prefix="b")
    if request.method == "POST":
        if not request.user.can("security", "change"):
            return render(request, "denied.html", status=403)
        what = request.POST.get("what")
        if what == "settings" and form.is_valid():
            form.save()
            log(request, "changed", "Security settings", ", ".join(form.changed_data) or "No change")
            messages.success(request, "Security settings saved.")
            return redirect("dashboard:security")
        if what == "block" and block_form.is_valid():
            BlockedAddress.objects.get_or_create(ip=block_form.cleaned_data["ip"], defaults={"reason": block_form.cleaned_data["reason"]})
            cache.delete("audit:blocked")
            blocked_ips()
            log(request, "created", f"Blocked address {block_form.cleaned_data['ip']}", block_form.cleaned_data["reason"])
            messages.success(request, "Address blocked.")
            return redirect("dashboard:security")
        if what == "unblock":
            item = BlockedAddress.objects.filter(pk=request.POST.get("id")).first()
            if item:
                item.delete()
                cache.delete("audit:blocked")
                log(request, "deleted", f"Blocked address {item.ip}")
                messages.success(request, f"{item.ip} unblocked.")
            return redirect("dashboard:security")
        if what == "signout":
            record = StaffSession.objects.filter(pk=request.POST.get("id")).select_related("user").first()
            if record and record.session_key != request.session.session_key:
                who = str(record.user)
                _end_sessions(StaffSession.objects.filter(pk=record.pk))
                log(request, "signed_out", f"Staff account: {who}", "Signed out by staff")
                messages.success(request, f"{who} was signed out.")
            return redirect("dashboard:security")
    sessions = StaffSession.objects.select_related("user")
    return render(request, "security.html", {"form": form, "block_form": block_form, "sessions": sessions, "blocked": BlockedAddress.objects.all(),
                                             "current": request.session.session_key, "last_backup": Backup.objects.filter(state="ready").first()})


# ─────────────────────────────────────────────────────────────
# AUDIT LOG
# ─────────────────────────────────────────────────────────────
@staff_can("audit")
def audit_log(request):
    qs = AuditLog.objects.all()
    if request.GET.get("who", "").isdigit():
        qs = qs.filter(actor_id=int(request.GET["who"]))
    if request.GET.get("action") in dict(ACTION_KINDS):
        qs = qs.filter(action=request.GET["action"])
    start, end = _date(request.GET.get("from")), _date(request.GET.get("to"), end=True)
    if start:
        qs = qs.filter(created_at__gte=start)
    if end:
        qs = qs.filter(created_at__lte=end)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(actor_label__icontains=q) | Q(record__icontains=q) | Q(change__icontains=q) | Q(ip__icontains=q))
    if request.GET.get("export") == "excel":
        rows = [[timezone.localtime(a.created_at).strftime("%Y-%m-%d %H:%M:%S"), a.actor_label, a.get_action_display(), a.record, a.change, a.ip or "", a.device] for a in qs[:20000]]
        log(request, "exported", "Audit log", f"{len(rows)} rows to Excel")
        return excel(build_workbook("Audit log", ["Time", "Who", "Action", "Record", "Change", "Address", "Device"], rows, notes=[f"Filters: {request.GET.urlencode() or 'none'}"]),
                     f"Audit log {timezone.localdate():%Y-%m-%d}.xlsx")
    staff = User.objects.filter(is_staff=True).order_by("first_name")
    return render(request, "audit.html", {"page": paginate(request, qs, 40), "staff": staff, "actions": ACTION_KINDS})


# ─────────────────────────────────────────────────────────────
# BACKUPS
# Made only when a superuser presses Make a backup. The zip is built in the
# background and kept outside the public media folder until downloaded.
# ─────────────────────────────────────────────────────────────
@super_only
def backups(request):
    if request.method == "POST":
        if backup_files.busy():
            messages.error(request, "A backup is already being made. Please wait for it to finish.")
        else:
            backup_files.start(request.user)
            log(request, "backup", "Backup started")
            messages.success(request, "Making the backup. It shows here when it is ready.")
        return redirect("dashboard:backups")
    items = Backup.objects.select_related("made_by")
    page = paginate(request, items, 10)
    return render(request, "backups.html", {"page": page, "items": page.object_list, "making": backup_files.busy(),
                                            "kept": getattr(settings, "BACKUPS_KEPT", 5)})


@super_only
def backups_state(request):
    """The page asks every few seconds while a backup is being made."""
    return JsonResponse({"making": backup_files.busy()})


@super_only
def backup_download(request, pk):
    item = get_object_or_404(Backup, pk=pk, state="ready")
    path = backup_files.path_of(item)
    if not path or not path.exists():
        messages.error(request, "That backup file is no longer on the server.")
        return redirect("dashboard:backups")
    log(request, "exported", str(item), f"Downloaded {item.size_label}")
    return FileResponse(path.open("rb"), as_attachment=True, filename=item.file_name, content_type="application/zip")


@super_only
@require_POST
def backup_delete(request, pk):
    item = get_object_or_404(Backup.objects.exclude(state="making"), pk=pk)
    label = str(item)
    backup_files.remove(item)
    log(request, "deleted", label)
    messages.success(request, "Backup deleted.")
    return redirect("dashboard:backups")
