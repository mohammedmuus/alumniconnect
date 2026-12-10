from django.shortcuts import redirect, render
from django.utils.http import urlencode

from audit.utils import log
from events.models import PAYMENT_STATUS
from profiles.models import School

from .access import excel, file_response, paginate
from .cohorts import NO_SCHOOL, PRIVACY, campaign_choices, export, get_source, school_counts, school_q, year_counts, year_q

FILTER_KEYS = ("q", "status", "campaign", "payment")


# ─────────────────────────────────────────────────────────────
# SCHOOLS, CLASS YEARS, PEOPLE
# One set of pages for every list of members in management.
# ─────────────────────────────────────────────────────────────
def _filters(request):
    """The list filters, carried from page to page as the user goes deeper."""
    return urlencode({k: request.GET[k] for k in FILTER_KEYS if request.GET.get(k)})


def _context(request, source, **extra):
    return {"source": source, "filters": _filters(request), "status": request.GET.get("status", ""), "q": (request.GET.get("q") or "").strip()[:80],
            "campaigns": campaign_choices() if source.has_campaign else [], "campaign": request.GET.get("campaign", ""),
            "payment": request.GET.get("payment", ""), "pay_statuses": PAYMENT_STATUS, "nav_key": source.nav_key, "schools_all": School.objects.order_by("order", "name"), **extra}


def _export(request, source, qs, default_school):
    choice = request.GET.get("school", default_school)
    if choice != "all" and not (choice.isdigit() and (int(choice) == NO_SCHOOL or School.objects.filter(pk=int(choice)).exists())):
        choice = "all"
    notes = [f"Filters: {_filters(request) or 'none'}", "Class years follow Form 4 / Year 10. Members who did only A-level / Year 12-13 at a school "
             "are placed with the class that finished Form 4 two years before them.", PRIVACY]
    data, name, kind = export(source, qs, choice, notes)
    log(request, "exported", source.title, f"School: {choice}. {qs.count():,} rows to {'a zip of workbooks' if kind == 'zip' else 'Excel'}")
    return excel(data, name) if kind == "xlsx" else file_response(data, name, "application/zip")


def cohort_schools(request, source):
    source = get_source(source)
    if not request.user.can(source.area):
        return render(request, "denied.html", status=403)
    request.nav_key = source.nav_key
    qs = source.filtered(request)
    if request.GET.get("export") == "excel":
        return _export(request, source, qs, "all")
    counts = school_counts(qs, source.prefix)
    find = (request.GET.get("find") or "").strip()[:80].lower()
    rows = [{"school": s, "count": counts.get(s.pk, 0)} for s in School.objects.order_by("order", "name")
            if not find or find in s.name.lower() or find in s.code.lower()]
    if counts.get(NO_SCHOOL):
        rows.append({"school": None, "count": counts[NO_SCHOOL]})
    return render(request, "cohort_schools.html", _context(request, source, rows=rows, total=qs.count(), find=find))


def cohort_years(request, source, school):
    source = get_source(source)
    if not request.user.can(source.area):
        return render(request, "denied.html", status=403)
    request.nav_key = source.nav_key
    if school == NO_SCHOOL:
        return redirect(f"{request.path}{NO_SCHOOL}/?{_filters(request)}")
    school_obj = School.objects.filter(pk=school).first()
    if school_obj is None:
        return redirect("dashboard:cohort_schools", source=source.slug)
    qs = source.filtered(request)
    if request.GET.get("export") == "excel":
        return _export(request, source, qs, str(school))
    rows = year_counts(qs, source.prefix, school)
    find = (request.GET.get("year") or "").strip()[:4]
    if find.isdigit():
        rows = [r for r in rows if str(r["year"]).startswith(find)]
    return render(request, "cohort_years.html", _context(request, source, school=school_obj, page=paginate(request, rows, 20), year_find=find))


def cohort_people(request, source, school, year):
    source = get_source(source)
    if not request.user.can(source.area):
        return render(request, "denied.html", status=403)
    request.nav_key = source.nav_key
    school_obj = School.objects.filter(pk=school).first() if school != NO_SCHOOL else None
    if school != NO_SCHOOL and school_obj is None:
        return redirect("dashboard:cohort_schools", source=source.slug)
    qs = source.filtered(request)
    if request.GET.get("export") == "excel":
        return _export(request, source, qs, str(school))
    qs = qs.filter(year_q(source.prefix, school, year) if school != NO_SCHOOL else school_q(source.prefix, NO_SCHOOL))
    page = paginate(request, qs, 25)
    page.items = [{"obj": o, "name": source.person(o)[0], "sub": source.person(o)[1], "status": source.status_text(o), "link": source.link(o),
                   "cells": source.row(o)} for o in page]
    return render(request, "cohort_people.html", _context(request, source, school=school_obj, school_id=school, year=year, page=page))


def members_by_school(request):
    return cohort_schools(request, "members")
