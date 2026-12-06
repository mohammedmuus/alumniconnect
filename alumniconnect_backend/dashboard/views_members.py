import shutil
from datetime import datetime, timedelta

from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.core.files.uploadedfile import UploadedFile
from django.db import connection, transaction
from django.db.models import Count, Q
from django.db.models.functions import TruncWeek
from django.http import QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User
from audit.models import AuditLog
from audit.utils import log
from emails.utils import send_branded
from events.models import Event, Registration
from giving.models import Donation
from profiles.idcard import card_pdf, card_png
from profiles.models import Profile, School
from profiles.services import erase_member

from .access import excel, file_response, paginate, pdf, staff_can
from .forms import InviteForm, MemberEmailForm, MemberForm, SchoolForm
from alumniconnect.branding import build_workbook

PAGE_SIZE = 25


# ─────────────────────────────────────────────────────────────
# OVERVIEW
# ─────────────────────────────────────────────────────────────
def _health():
    items = []
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        items.append(("Database", connection.vendor.title(), "ok"))
    except Exception:
        items.append(("Database", "Not reachable", "bad"))
    try:
        cache.set("health", 1, 5)
        ok = cache.get("health") == 1
        name = "Redis" if settings.REDIS_URL else "Memory"
        items.append(("Cache", f"{name}, working" if ok else f"{name}, not working", "ok" if ok else "bad"))
    except Exception:
        items.append(("Cache", "Not reachable", "bad"))
    backend = settings.EMAIL_BACKEND.rsplit(".", 2)[-2]
    items.append(("Email sending", "SMTP" if backend == "smtp" else "Printed to the console", "ok" if backend == "smtp" else "warn"))
    last = AuditLog.objects.filter(action="backup").first()
    items.append(("Last backup", timezone.localtime(last.created_at).strftime("%d %b %Y %H:%M") if last else "None yet", "ok" if last and timezone.now() - last.created_at < timedelta(days=8) else "warn"))
    disk = shutil.disk_usage(settings.BASE_DIR)
    used = int(disk.used * 100 / disk.total)
    items.append(("Disk", f"{used}% used", "ok" if used < 80 else "warn"))
    return items


def overview(request):
    now = timezone.now()
    week = now - timedelta(days=7)
    profiles = Profile.objects.filter(user__is_active=True)
    weeks = int(request.GET.get("weeks", 12)) if request.GET.get("weeks") in ("4", "12", "52") else 12
    this_monday = timezone.localdate() - timedelta(days=timezone.localdate().weekday())
    start = this_monday - timedelta(weeks=weeks - 1)
    since = timezone.make_aware(datetime.combine(start, datetime.min.time()))
    rows = (Profile.objects.filter(created_at__gte=since).annotate(w=TruncWeek("created_at")).values("w")
            .annotate(web=Count("id", filter=Q(source__in=["web", "staff"])), apps=Count("id", filter=Q(source__in=["android", "ios"]))))
    by_week = {timezone.localtime(r["w"]).date() if timezone.is_aware(r["w"]) else r["w"].date(): r for r in rows}
    series = []
    for i in range(weeks):
        day = start + timedelta(weeks=i)
        r = by_week.get(day, {})
        series.append({"label": day.strftime("%d %b"), "web": r.get("web", 0), "apps": r.get("apps", 0)})
    peak = max([max(s["web"], s["apps"]) for s in series] + [1])
    step = 600 / max(len(series), 1)
    for i, s in enumerate(series):
        s["x"] = round(i * step + step * 0.2, 1)
        s["w"] = round(step * 0.6, 1)
        s["h"] = round(s["web"] / peak * 170, 1)
        s["y"] = round(190 - s["h"], 1)
        s["ly"] = round(190 - s["apps"] / peak * 170, 1)
        s["lx"] = round(i * step + step * 0.5, 1)
    line = " ".join(f"{s['lx']},{s['ly']}" for s in series)
    pending_events = Event.objects.filter(status="pending").count()
    kpis = [
        ("Members", f"{profiles.count():,}", f"+{profiles.filter(created_at__gte=week).count()} this week", "g"),
        ("Joined from the apps", f"{profiles.filter(source__in=['android', 'ios']).count():,}", f"Android {profiles.filter(source='android').count()}, iOS {profiles.filter(source='ios').count()}", ""),
        ("Events waiting for review", str(pending_events), "Open the events page" if pending_events else "Nothing waiting", "w" if pending_events else ""),
        ("Upcoming events", str(Event.objects.filter(status="published", starts_at__gte=now).count()), f"{Registration.objects.filter(event__starts_at__gte=now).count():,} registered", ""),
        ("Given this month", f"TSh {sum(Donation.objects.filter(status='paid', paid_at__year=now.year, paid_at__month=now.month).values_list('amount', flat=True)):,}", f"{Donation.objects.filter(status='paid', paid_at__year=now.year, paid_at__month=now.month).count()} gifts", "g"),
        ("Staff signed in", str(User.objects.filter(staff_sessions__isnull=False).distinct().count()), "Right now", ""),
        ("Schools", str(School.objects.filter(is_active=True).count()), "Shown at sign up", ""),
        ("Suspended members", str(Profile.objects.filter(user__is_active=False).count()), "", "w"),
    ]
    context = {
        "kpis": kpis, "series": series, "line": line, "weeks": weeks, "health": _health(),
        "newest": Profile.objects.select_related("user", "olevel_school", "alevel_school")[:6],
        "activity": AuditLog.objects.all()[:12],
    }
    return render(request, "overview.html", context)


# ─────────────────────────────────────────────────────────────
# MEMBERS
# ─────────────────────────────────────────────────────────────
def _member_queryset(request):
    qs = Profile.objects.select_related("user", "olevel_school", "alevel_school")
    tab = request.GET.get("tab", "all")
    if tab == "active":
        qs = qs.filter(user__is_active=True)
    elif tab == "suspended":
        qs = qs.filter(user__is_active=False)
    elif tab == "jobs":
        qs = qs.filter(posts_jobs=True)
    elif tab == "mentors":
        qs = qs.filter(mentors=True)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q) | Q(user__email__icontains=q)
                       | Q(user__phone__icontains=q) | Q(member_id__icontains=q) | Q(workplace__icontains=q) | Q(city__icontains=q))
    if request.GET.get("school", "").isdigit():
        school = int(request.GET["school"])
        qs = qs.filter(Q(olevel_school_id=school) | Q(alevel_school_id=school))
    if request.GET.get("year", "").isdigit():
        year = int(request.GET["year"])
        qs = qs.filter(Q(olevel_year=year) | Q(alevel_year=year))
    if request.GET.get("country"):
        qs = qs.filter(country=request.GET["country"])
    return qs, tab


@staff_can("members")
def member_list(request):
    qs, tab = _member_queryset(request)
    if request.GET.get("export") == "excel":
        if not request.user.can("members", "change"):
            return render(request, "denied.html", status=403)
        rows = [[p.member_id, p.user.get_full_name(), p.user.email, p.user.phone, p.olevel_school.name if p.olevel_school else "", p.olevel_year or "",
                 p.alevel_school.name if p.alevel_school else "", p.alevel_year or "", p.headline, p.workplace, p.city, p.country,
                 "Yes" if p.posts_jobs else "No", "Yes" if p.mentors else "No", "Active" if p.user.is_active else "Suspended",
                 timezone.localtime(p.created_at).strftime("%Y-%m-%d")] for p in qs]
        data = build_workbook("Members", ["Member ID", "Name", "Email", "Phone", "Form 4 school", "Form 4 year", "Form 6 school", "Form 6 year", "Work", "Workplace", "City", "Country", "Posts jobs", "Mentors", "Status", "Joined"], rows,
                              notes=[f"Filters: {request.GET.urlencode() or 'none'}", "This file holds personal details. Keep it private and delete it when you no longer need it."])
        log(request, "exported", "Members list", f"{len(rows):,} rows to Excel")
        return excel(data, f"Members {timezone.localdate():%Y-%m-%d}.xlsx")
    tabs = [("all", "All"), ("active", "Active"), ("suspended", "Suspended"), ("jobs", "Post jobs"), ("mentors", "Mentors")]
    years = sorted(set(Profile.objects.exclude(olevel_year=None).values_list("olevel_year", flat=True)) | set(Profile.objects.exclude(alevel_year=None).values_list("alevel_year", flat=True)), reverse=True)
    context = {
        "page": paginate(request, qs, PAGE_SIZE), "tab": tab, "tabs": tabs, "schools": School.objects.all(), "years": years,
        "countries": Profile.objects.exclude(country="").values_list("country", flat=True).distinct().order_by("country"),
        "email_form": MemberEmailForm(),
    }
    return render(request, "members.html", context)


@staff_can("members", "change")
@require_POST
def member_bulk(request):
    ids = [i for i in request.POST.getlist("ids") if i.isdigit()]
    action = request.POST.get("action")
    profiles = Profile.objects.filter(pk__in=ids).select_related("user")
    if not profiles:
        messages.error(request, "Choose at least one member.")
        return _back_to_members(request)
    if action in ("suspend", "activate"):
        active = action == "activate"
        count = User.objects.filter(profile__in=profiles, is_staff=False).update(is_active=active)
        log(request, "changed", "Members", f"{count} {'activated' if active else 'suspended'}")
        messages.success(request, f"{count} {'member is' if count == 1 else 'members are'} now {'active' if active else 'suspended'}.")
    elif action == "delete":
        if not request.user.is_superuser:
            messages.error(request, "Only a super admin can delete members.")
            return _back_to_members(request)
        removed = []
        for p in profiles.exclude(user__is_staff=True):
            removed.append(f"{p.user} {p.member_id or ''}".strip())
            erase_member(p.user)
        for label in removed:
            log(request, "deleted", f"Member: {label}", "Deleted by a super admin")
        messages.success(request, f"{len(removed)} {'member was' if len(removed) == 1 else 'members were'} deleted.")
        if request.POST.get("from") == "detail":
            return redirect("dashboard:members")
    elif action == "email":
        form = MemberEmailForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Add a subject and a message.")
        else:
            sent = 0
            for p in profiles.filter(user__is_active=True):
                sent += send_branded(p.user.email, form.cleaned_data["subject"], "member_message", {"name": p.user.first_name, "body": form.cleaned_data["body"]})
            log(request, "sent", "Email to members", f"{form.cleaned_data['subject']} to {sent}")
            messages.success(request, f"Email sent to {sent} {'member' if sent == 1 else 'members'}.")
    return _back_to_members(request)


def _back_to_members(request):
    query = QueryDict(request.POST.get("qs", "").lstrip("?")).urlencode()
    return redirect(f"{reverse('dashboard:members')}{'?' + query if query else ''}")


def _save_member(form, user, profile):
    data = form.cleaned_data
    id_source = (profile.id_school.pk if profile.id_school else None, profile.id_year) if profile.pk else None
    user.first_name, user.last_name, user.email, user.phone = data["first_name"].strip(), data["last_name"].strip(), data["email"], data["phone"].strip()
    user.save()
    for name in ("olevel_school", "olevel_year", "alevel_school", "alevel_year"):
        if not form.fields[name].disabled:
            setattr(profile, name, data[name])
    for name in ("headline", "workplace", "city", "country", "posts_jobs", "mentors"):
        setattr(profile, name, data[name])
    if getattr(form, "full", False):
        for name in ("field", "bio", "show_email", "show_phone", "show_workplace", "show_in_search", "email_notes", "rep_olevel", "rep_alevel"):
            setattr(profile, name, data[name])
        if (data["rep_olevel"] or data["rep_alevel"]) and profile.approved_at is None:
            # A representative is trusted by the admin who names them.
            profile.approved_at = timezone.now()
        if data.get("remove_photo") and profile.photo:
            profile.photo.delete(save=False)
            profile.photo = None
        # An unchanged photo field returns the current file; only a new upload replaces it.
        if isinstance(data.get("photo"), UploadedFile):
            if profile.photo:
                profile.photo.delete(save=False)
            profile.photo = data["photo"]
        typed = data.get("member_id")
        if typed and typed != profile.member_id:
            profile.member_id = typed
        elif id_source and id_source != (profile.id_school.pk if profile.id_school else None, profile.id_year):
            # The school or year behind the ID changed, so the member gets the next ID for the new one.
            profile.member_id = None
    profile.user = user
    profile.save()
    return profile


@staff_can("members", "add")
def member_add(request):
    form = MemberForm(request.POST or None, initial={"country": "Tanzania"})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = User(is_active=True)
            user.set_unusable_password()
            profile = _save_member(form, user, Profile(source="staff", approved_at=timezone.now(), approved_by=request.user))
        log(request, "created", f"Member: {user}", f"ID {profile.member_id}")
        messages.success(request, f"{user} was added with member ID {profile.member_id}.")
        return redirect("dashboard:member_detail", pk=profile.pk)
    return render(request, "member_form.html", {"form": form, "title": "Add member"})


@staff_can("members")
def member_detail(request, pk):
    profile = get_object_or_404(Profile.objects.select_related("user", "olevel_school", "alevel_school"), pk=pk)
    form = None
    if request.user.can("members", "change"):
        initial = {"first_name": profile.user.first_name, "last_name": profile.user.last_name, "email": profile.user.email, "phone": profile.user.phone,
                   "olevel_school": profile.olevel_school_id, "olevel_year": profile.olevel_year or "", "alevel_school": profile.alevel_school_id,
                   "alevel_year": profile.alevel_year or "", "headline": profile.headline, "workplace": profile.workplace, "city": profile.city,
                   "country": profile.country, "posts_jobs": profile.posts_jobs, "mentors": profile.mentors,
                   "field": profile.field_id, "bio": profile.bio, "photo": profile.photo, "member_id": profile.member_id, "show_email": profile.show_email,
                   "show_phone": profile.show_phone, "show_workplace": profile.show_workplace, "show_in_search": profile.show_in_search,
                   "email_notes": profile.email_notes, "rep_olevel": profile.rep_olevel, "rep_alevel": profile.rep_alevel}
        full = request.user.is_superuser
        form = MemberForm(request.POST or None, request.FILES or None, member=profile, full=full, initial=initial)
        if request.method == "POST" and form.is_valid():
            old_id = profile.member_id
            with transaction.atomic():
                _save_member(form, profile.user, profile)
            change = "Details updated" if profile.member_id == old_id else f"Details updated. Member ID {old_id} changed to {profile.member_id}"
            log(request, "changed", f"Member: {profile.user}", change)
            messages.success(request, "Member details saved.")
            return redirect("dashboard:member_detail", pk=profile.pk)
    registrations = Registration.objects.filter(user=profile.user).select_related("event")[:10]
    donations = Donation.objects.filter(user=profile.user).select_related("campaign")[:10]
    return render(request, "member_detail.html", {"profile": profile, "form": form, "registrations": registrations, "donations": donations})


@staff_can("members")
def member_card(request, pk, kind):
    profile = get_object_or_404(Profile.objects.select_related("user", "olevel_school", "alevel_school"), pk=pk)
    name = f"{profile.user.get_full_name()} {profile.member_id} ID card"
    if kind == "pdf":
        return pdf(card_pdf(profile), f"{name}.pdf")
    response = file_response(card_png(profile), f"{name}.png", "image/png")
    if request.GET.get("view"):
        response["Content-Disposition"] = "inline"
        response["Cache-Control"] = "no-store, private"
    return response


@staff_can("members", "change")
def member_invite(request):
    form = InviteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        link = f"{settings.SITE_URL}/portal/join/"
        sent = sum(send_branded(email, "You are invited to Alumni Connect", "member_invite", {"link": link, "sender": request.user.get_full_name() or "Alumni Connect"}) for email in form.cleaned_data["emails"])
        log(request, "sent", "Member invitations", f"{sent} sent")
        messages.success(request, f"{sent} {'invitation' if sent == 1 else 'invitations'} sent.")
        return redirect("dashboard:members")
    return render(request, "member_invite.html", {"form": form})


# ─────────────────────────────────────────────────────────────
# SCHOOLS
# ─────────────────────────────────────────────────────────────
@staff_can("members")
def school_list(request):
    schools = School.objects.annotate(o=Count("olevel_members", distinct=True), a=Count("alevel_members", distinct=True))
    return render(request, "schools.html", {"schools": schools})


@staff_can("members", "change")
def school_edit(request, pk=None):
    school = get_object_or_404(School, pk=pk) if pk else None
    form = SchoolForm(request.POST or None, request.FILES or None, instance=school)
    if request.method == "POST" and form.is_valid():
        school = form.save()
        log(request, "changed" if pk else "created", f"School: {school}", f"Code {school.code}")
        messages.success(request, f"{school} saved.")
        return redirect("dashboard:schools")
    return render(request, "form_page.html", {"form": form, "title": f"Edit {school}" if school else "Add school", "back": "dashboard:schools",
                                              "crumb": "Members / Schools", "note": "Upload the logo as a PNG. It is printed on the member ID cards of this school."})


# ─────────────────────────────────────────────────────────────
# REPORTED MEMBERS
# Reports members send from a profile. Staff look, act on the account
# if needed, and mark the report done.
# ─────────────────────────────────────────────────────────────
@staff_can("members")
def member_reports(request):
    from network.models import MemberReport

    if request.method == "POST":
        if not request.user.can("members", "change"):
            return render(request, "denied.html", status=403)
        item = get_object_or_404(MemberReport, pk=request.POST.get("id"), resolved_at__isnull=True)
        item.resolved_at, item.resolved_by = timezone.now(), request.user
        item.save(update_fields=["resolved_at", "resolved_by"])
        log(request, "changed", f"Report about {item.member}", "Marked done")
        messages.success(request, "Report marked as done.")
        return redirect(f"{reverse('dashboard:member_reports')}?tab=open")
    tab = "done" if request.GET.get("tab") == "done" else "open"
    rows = MemberReport.objects.select_related("member__profile", "reporter").filter(resolved_at__isnull=(tab == "open"))
    page = paginate(request, rows, 20)
    return render(request, "member_reports.html", {"page": page, "tab": tab, "nav_key": "members",
                                                   "open_count": MemberReport.objects.filter(resolved_at__isnull=True).count()})
