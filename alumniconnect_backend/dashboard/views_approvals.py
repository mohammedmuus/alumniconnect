"""
Membership approvals, arranged the way classes are: schools, then years,
then the Form 4 / Year 10 and A-level / Year 12-13 batches, then the members.
Alumni admins can approve anyone and name class representatives here.
"""
from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from alumniconnect.branding import build_workbook
from audit.utils import log
from profiles.approval import LEVELS, approve, batch_q
from profiles.models import Profile, School

from .access import excel, paginate, staff_can
from .cohorts import ALEVEL_GAP, class_year, school_q, year_q

STATUSES = [("waiting", "Waiting"), ("approved", "Approved"), ("all", "All")]


def _members():
    return Profile.objects.filter(user__is_active=True).exclude(member_id=None).select_related("user", "olevel_school", "alevel_school", "approved_by")


def _waiting_q():
    return Q(approved_at__isnull=True)


def _export(request, qs, title):
    rows = [[p.member_id, p.user.get_full_name(), p.user.email, p.user.phone,
             f"{p.olevel_school.name}, {p.olevel_year}" if p.olevel_year else "N/A",
             f"{p.alevel_school.name}, {p.alevel_year}" if p.alevel_year else "N/A",
             "Approved" if p.approved_at else "Waiting",
             timezone.localtime(p.approved_at).strftime("%Y-%m-%d") if p.approved_at else "",
             (p.approved_by.get_full_name() or p.approved_by.email) if p.approved_by else "",
             "Yes" if p.is_rep else "No", timezone.localtime(p.created_at).strftime("%Y-%m-%d")] for p in qs]
    data = build_workbook(title, ["Member ID", "Name", "Email", "Phone", "Form 4 / Year 10", "A-level / Year 12-13", "Status", "Approved on",
                                  "Approved by", "Class representative", "Joined"], rows,
                          notes=[f"Filters: {request.GET.urlencode() or 'none'}", "This file holds personal details. Keep it private and delete it when you no longer need it."])
    log(request, "exported", title, f"{len(rows):,} rows to Excel")
    return excel(data, f"{title} {timezone.localdate():%Y-%m-%d}.xlsx")


@staff_can("members")
def approvals(request):
    """Every school, with how many members wait and how many are approved."""
    q = (request.GET.get("q") or "").strip()[:80]
    if request.GET.get("export") == "excel" and request.user.can("members", "change"):
        return _export(request, _members().filter(_waiting_q()).order_by("created_at"), "Members waiting for approval")
    schools = School.objects.all()
    if q:
        schools = schools.filter(Q(name__icontains=q) | Q(code__icontains=q))
    rows = []
    for school in schools.order_by("order", "name"):
        members = _members().filter(Q(olevel_school=school) | Q(alevel_school=school))
        counts = members.aggregate(total=Count("pk"), waiting=Count("pk", filter=_waiting_q()), reps=Count("pk", filter=Q(rep_olevel=True, olevel_school=school) | Q(rep_alevel=True, alevel_school=school)))
        rows.append({"school": school, **counts})
    if request.GET.get("only") == "waiting":
        rows = [r for r in rows if r["waiting"]]
    return render(request, "approvals.html", {"rows": rows, "q": q, "only": request.GET.get("only", ""), "can_change": request.user.can("members", "change")})


@staff_can("members")
def approval_school(request, pk):
    """The classes of one school by year. Open a year to see its members."""
    school = get_object_or_404(School, pk=pk)
    q = (request.GET.get("q") or "").strip()[:4]
    members = _members().filter(school_q("", school.pk))
    years = {}
    for os, oy, als, ay, approved, rep_o, rep_a in members.values_list("olevel_school_id", "olevel_year", "alevel_school_id", "alevel_year",
                                                                      "approved_at", "rep_olevel", "rep_alevel"):
        year, alevel_only = class_year(os, oy, als, ay, school.pk)
        if year is None:
            continue
        row = years.setdefault(year, {"year": year, "total": 0, "olevel": 0, "alevel": 0, "waiting": 0, "reps": 0})
        row["total"] += 1
        row["alevel" if alevel_only else "olevel"] += 1
        row["waiting"] += approved is None
        row["reps"] += bool(rep_a if alevel_only else rep_o)
    rows = sorted(years.values(), key=lambda r: r["year"], reverse=True)
    if q.isdigit():
        rows = [r for r in rows if str(r["year"]).startswith(q)]
    if request.GET.get("only") == "waiting":
        rows = [r for r in rows if r["waiting"]]
    if request.GET.get("export") == "excel" and request.user.can("members", "change"):
        qs = members
        if request.GET.get("only") == "waiting":
            qs = qs.filter(_waiting_q())
        return _export(request, qs.order_by("created_at"), f"{school.code} approvals")
    page = paginate(request, rows, 20)
    return render(request, "approval_school.html", {"school": school, "page": page, "q": q, "only": request.GET.get("only", "")})


def _class(school, year):
    return _members().filter(year_q("", school.pk, year))


def _list(request, qs):
    status = request.GET.get("status", "waiting")
    status = status if status in dict(STATUSES) else "waiting"
    q = (request.GET.get("q") or "").strip()[:80]
    if status == "waiting":
        qs = qs.filter(_waiting_q())
    elif status == "approved":
        qs = qs.exclude(_waiting_q())
    if q:
        qs = qs.filter(Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q) | Q(user__email__icontains=q) | Q(member_id__icontains=q) | Q(user__phone__icontains=q))
    return qs.order_by("approved_at", "-created_at"), status, q


@staff_can("members")
def approval_year(request, pk, year):
    """Every member of one class: Form 4 / Year 10 that year, with those who did only A-level here two years later."""
    school = get_object_or_404(School, pk=pk)
    everyone = _class(school, year)
    reps = everyone.filter(Q(rep_olevel=True, olevel_school=school, olevel_year=year) | Q(rep_alevel=True, alevel_school=school, alevel_year=year + ALEVEL_GAP))
    qs, status, q = _list(request, everyone)
    if request.GET.get("export") == "excel" and request.user.can("members", "change"):
        return _export(request, qs, f"{school.code} class of {year}")
    return render(request, "approval_batch.html", {"school": school, "year": year, "level": "", "level_label": "", "page": paginate(request, qs, 25),
                                                   "reps": reps, "status": status, "statuses": STATUSES, "q": q})


@staff_can("members", "change")
@require_POST
def approval_year_action(request, pk, year):
    school = get_object_or_404(School, pk=pk)
    back = reverse("dashboard:approval_year", args=[school.pk, year])
    nxt = request.POST.get("next", "")
    back = nxt if nxt.startswith(back) else back
    ids = [i for i in request.POST.getlist("ids") if i.isdigit()]
    profiles = list(_class(school, year).filter(pk__in=ids))
    action = request.POST.get("action")
    if not profiles:
        messages.error(request, "Choose at least one member.")
        return redirect(back)
    if action == "approve":
        done = sum(1 for p in profiles if not approve(request.user, p, request))
        messages.success(request, f"{done} {'member' if done == 1 else 'members'} approved." if done else "They were already approved.")
    elif action in ("rep_on", "rep_off"):
        on = action == "rep_on"
        for p in profiles:
            level = "olevel" if p.olevel_school_id == school.pk and p.olevel_year == year else "alevel"
            setattr(p, f"rep_{level}", on)
            fields = [f"rep_{level}"]
            if on and p.approved_at is None:
                p.approved_at, p.approved_by = timezone.now(), request.user
                fields += ["approved_at", "approved_by"]
            p.save(update_fields=fields)
            log(request, "changed", p.user, f"{'Named' if on else 'No longer'} class representative, {school.code} {getattr(p, f'{level}_year')} {LEVELS[level]}")
        messages.success(request, f"{len(profiles)} {'member is' if len(profiles) == 1 else 'members are'} {'now' if on else 'no longer'} class representatives.")
    return redirect(back)


def _batch(school, year, level):
    return _members().filter(batch_q(level, school.pk, year))


@staff_can("members")
def approval_batch(request, pk, year, level):
    """The members of one batch, waiting first, with search, filters and export."""
    school = get_object_or_404(School, pk=pk)
    if level not in LEVELS:
        return redirect("dashboard:approval_school", pk=school.pk)
    status = request.GET.get("status", "waiting")
    status = status if status in dict(STATUSES) else "waiting"
    q = (request.GET.get("q") or "").strip()[:80]
    qs = _batch(school, year, level)
    reps = qs.filter(**{f"rep_{level}": True})
    if status == "waiting":
        qs = qs.filter(_waiting_q())
    elif status == "approved":
        qs = qs.exclude(_waiting_q())
    if q:
        qs = qs.filter(Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q) | Q(user__email__icontains=q) | Q(member_id__icontains=q) | Q(user__phone__icontains=q))
    qs = qs.order_by("approved_at", "-created_at")
    if request.GET.get("export") == "excel" and request.user.can("members", "change"):
        return _export(request, qs, f"{school.code} {year} {'Form 4' if level == 'olevel' else 'A-level'}")
    return render(request, "approval_batch.html", {"school": school, "year": year, "level": level, "level_label": LEVELS[level],
                                                   "page": paginate(request, qs, 25), "reps": reps, "status": status, "statuses": STATUSES, "q": q})


@staff_can("members", "change")
@require_POST
def approval_action(request, pk, year, level):
    school = get_object_or_404(School, pk=pk)
    back = request.POST.get("next", "")
    back = back if back.startswith(reverse("dashboard:approvals")) else reverse("dashboard:approval_batch", args=[school.pk, year, level])
    if level not in LEVELS:
        return redirect(back)
    ids = [i for i in request.POST.getlist("ids") if i.isdigit()]
    profiles = list(_batch(school, year, level).filter(pk__in=ids))
    action = request.POST.get("action")
    if not profiles:
        messages.error(request, "Choose at least one member.")
        return redirect(back)
    if action == "approve":
        done = sum(1 for p in profiles if not approve(request.user, p, request))
        messages.success(request, f"{done} {'member' if done == 1 else 'members'} approved." if done else "They were already approved.")
    elif action in ("rep_on", "rep_off"):
        on = action == "rep_on"
        for p in profiles:
            setattr(p, f"rep_{level}", on)
            fields = [f"rep_{level}"]
            if on and p.approved_at is None:
                p.approved_at, p.approved_by = timezone.now(), request.user
                fields += ["approved_at", "approved_by"]
            p.save(update_fields=fields)
            log(request, "changed", p.user, f"{'Named' if on else 'No longer'} class representative, {school.code} {year} {LEVELS[level]}")
        messages.success(request, f"{len(profiles)} {'member is' if len(profiles) == 1 else 'members are'} {'now' if on else 'no longer'} class representatives.")
    return redirect(back)
