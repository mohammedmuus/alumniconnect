"""
Every list of members in management is arranged the same way: schools,
then class years, then the people. A class year is the Form 4 / Year 10
year at that school. A member who did only A-level / Year 12-13 there
joins the class that finished Form 4 two years before them, so each class
holds its own A-level members too.

Each kind of list (members, event registrations, gifts, pledges, job
applications, mentoring) is a Source: where its rows come from, how a row
reaches the member's profile, and how a row is shown and exported.
"""
import io
import uuid
import zipfile
from collections import defaultdict

from django.db.models import Q
from django.http import Http404
from django.urls import reverse
from django.utils import timezone

from alumniconnect.branding import build_book
from events.models import PAYMENT_STATUS, Event, Registration
from giving.models import DONATION_STATUS, PLEDGE_STATUS, Campaign, Donation, Pledge
from jobs.models import APPLICATION_STATUS, JobApplication
from mentoring.models import REQUEST_STATUS, MentorOffer, MentorRequest
from profiles.models import Profile, School

ALEVEL_GAP = 2
NO_SCHOOL = 0
PRIVACY = "This file holds personal details. Keep it private and delete it when you no longer need it."


# ─────────────────────────────────────────────────────────────
# CLASS YEARS
# ─────────────────────────────────────────────────────────────
def school_q(prefix, school_id):
    if school_id == NO_SCHOOL:
        return Q(**{f"{prefix}olevel_school__isnull": True, f"{prefix}alevel_school__isnull": True})
    return Q(**{f"{prefix}olevel_school_id": school_id}) | Q(**{f"{prefix}alevel_school_id": school_id})


def year_q(prefix, school_id, year):
    if school_id == NO_SCHOOL:
        return school_q(prefix, NO_SCHOOL)
    olevel = Q(**{f"{prefix}olevel_school_id": school_id, f"{prefix}olevel_year": year})
    alevel = Q(**{f"{prefix}alevel_school_id": school_id, f"{prefix}alevel_year": year + ALEVEL_GAP}) & ~Q(**{f"{prefix}olevel_school_id": school_id})
    return olevel | alevel


def class_year(os, oy, als, ay, school_id):
    """The class year of one member at one school, and whether they belong through A-level only."""
    if os == school_id and oy:
        return oy, False
    if als == school_id and ay:
        return ay - ALEVEL_GAP, True
    return None, False


def _places(qs, prefix):
    fields = [f"{prefix}olevel_school_id", f"{prefix}olevel_year", f"{prefix}alevel_school_id", f"{prefix}alevel_year"]
    return qs.values_list("pk", *fields)


def school_counts(qs, prefix):
    counts = defaultdict(int)
    for _, os, oy, als, ay in _places(qs, prefix):
        schools = {s for s in (os, als) if s}
        for s in schools or {NO_SCHOOL}:
            counts[s] += 1
    return counts


def year_counts(qs, prefix, school_id):
    years = {}
    for _, os, oy, als, ay in _places(qs.filter(school_q(prefix, school_id)), prefix):
        year, alevel_only = class_year(os, oy, als, ay, school_id)
        if year is None:
            continue
        row = years.setdefault(year, {"year": year, "total": 0, "olevel": 0, "alevel": 0})
        row["total"] += 1
        row["alevel" if alevel_only else "olevel"] += 1
    return sorted(years.values(), key=lambda r: r["year"], reverse=True)


# ─────────────────────────────────────────────────────────────
# SOURCES
# ─────────────────────────────────────────────────────────────
def _person(user, name="", email=""):
    if user is not None:
        return user.get_full_name() or user.email, user.email
    return name or "Guest", email


def _school_year(profile, level):
    if profile is None:
        return "N/A"
    school, year = getattr(profile, f"{level}_school"), getattr(profile, f"{level}_year")
    return f"{school.name}, {year}" if school and year else "N/A"


def _profile(user):
    if user is None:
        return None
    try:
        return user.profile
    except Profile.DoesNotExist:
        return None


def _date(value):
    return timezone.localtime(value).strftime("%Y-%m-%d") if value else ""


class Source:
    key = ""
    back_name = ""
    back_query = ""
    title = ""
    area = "members"
    nav_key = "members"
    prefix = "user__profile__"
    statuses = []
    status_field = "status"
    search_fields = []
    money_columns = ()
    all_in_one_book = False
    has_campaign = False
    back_url = None
    back_label = ""

    def __init__(self, arg=None):
        self.arg = arg
        if self.back_name:
            self.back_url = reverse(self.back_name) + self.back_query

    @property
    def slug(self):
        return self.key

    def queryset(self):
        raise NotImplementedError

    def with_status(self, qs, status):
        return qs.filter(**{self.status_field: status})

    def filtered(self, request):
        qs = self.queryset()
        status = request.GET.get("status", "")
        if status and status in dict(self.statuses):
            qs = self.with_status(qs, status)
        if self.has_campaign and request.GET.get("campaign", "").isdigit():
            qs = qs.filter(campaign_id=int(request.GET["campaign"]))
        q = (request.GET.get("q") or "").strip()[:80]
        if q and self.search_fields:
            cond = Q()
            for f in self.search_fields:
                cond |= Q(**{f"{f}__icontains": q})
            qs = qs.filter(cond)
        return qs

    headers = []

    def row(self, obj):
        raise NotImplementedError

    def person(self, obj):
        return _person(getattr(obj, "user", None))

    def status_text(self, obj):
        return obj.get_status_display() if hasattr(obj, "get_status_display") else getattr(obj, self.status_field, "")

    def link(self, obj):
        profile = _profile(getattr(obj, "user", None))
        return reverse("dashboard:member_detail", args=[profile.pk]) if profile and profile.member_id else None


class MembersSource(Source):
    key, title, area, nav_key, prefix = "members", "Members", "members", "members", ""
    back_name, back_label = "dashboard:members", "Plain list"
    statuses = [("waiting", "Waiting"), ("approved", "Approved")]
    search_fields = ["user__first_name", "user__last_name", "user__email", "user__phone", "member_id"]
    headers = ["Member ID", "Name", "Email", "Phone", "Form 4 / Year 10", "A-level / Year 12-13", "Status", "Class representative", "Joined"]

    def queryset(self):
        return Profile.objects.filter(user__is_active=True).exclude(member_id=None).select_related("user", "olevel_school", "alevel_school").order_by("user__first_name", "user__last_name")

    def with_status(self, qs, status):
        return qs.filter(approved_at__isnull=status == "waiting")

    def row(self, p):
        return [p.member_id, p.user.get_full_name(), p.user.email, p.user.phone, _school_year(p, "olevel"), _school_year(p, "alevel"),
                self.status_text(p), "Yes" if p.is_rep else "No", _date(p.created_at)]

    def person(self, p):
        return _person(p.user)

    def status_text(self, p):
        return "Approved" if p.approved_at else "Waiting"

    def link(self, p):
        return reverse("dashboard:member_detail", args=[p.pk])


class EventSource(Source):
    area, nav_key = "events", "events"
    all_in_one_book = True
    status_field = "status"
    search_fields = ["name", "email", "phone", "member_id", "ticket_code"]

    def __init__(self, arg=None):
        super().__init__(arg)
        try:
            self.event = Event.objects.select_related("event_type").get(pk=uuid.UUID(str(arg)))
        except (ValueError, Event.DoesNotExist):
            raise Http404
        self.title = f"{self.event.title} registrations"
        self.statuses = [(s, s) for s in self.event.event_type.status_list]
        self.back_url = reverse("dashboard:registrations", args=[self.event.pk])
        self.back_label = "Plain list"
        self.headers = ["Name", "Member ID", "Phone", "Form 4 / Year 10", "A-level / Year 12-13", "People", "Status"] + (
            ["Payment", "Paid TSh", "Reference"] if self.event.is_paid else []) + ["Ticket"]
        self.money_columns = (9,) if self.event.is_paid else ()

    @property
    def slug(self):
        return f"event-{self.event.pk}"

    def queryset(self):
        return Registration.objects.filter(event=self.event).select_related("user__profile__olevel_school", "user__profile__alevel_school").order_by("name")

    def filtered(self, request):
        qs = super().filtered(request)
        pay = request.GET.get("payment", "")
        if pay in dict(PAYMENT_STATUS):
            qs = qs.filter(payment_status=pay)
        return qs

    def row(self, r):
        p = _profile(r.user)
        return [r.name, r.member_id, r.phone, _school_year(p, "olevel"), _school_year(p, "alevel"), r.people, r.status] + (
            [r.get_payment_status_display(), r.amount, r.payment_reference] if self.event.is_paid else []) + [r.ticket_code]

    def person(self, r):
        return r.name, r.member_id or r.phone

    def status_text(self, r):
        return r.status

    def link(self, r):
        return reverse("dashboard:registration_edit", args=[self.event.pk, r.pk])


class DonationsSource(Source):
    key, title, area, nav_key = "donations", "Gifts", "giving", "giving"
    back_name, back_label = "dashboard:giving", "Giving"
    has_campaign = True
    statuses = DONATION_STATUS
    search_fields = ["name", "email", "phone", "reference"]
    headers = ["Reference", "Name", "Email", "Phone", "Form 4 / Year 10", "A-level / Year 12-13", "Campaign", "Method", "Status", "Amount TSh", "Paid on"]
    money_columns = (10,)

    def queryset(self):
        return Donation.objects.select_related("campaign", "user__profile__olevel_school", "user__profile__alevel_school").order_by("-created_at")


    def row(self, d):
        p = _profile(d.user)
        return [d.reference, d.name, d.email, d.phone, _school_year(p, "olevel"), _school_year(p, "alevel"), d.campaign.title,
                d.get_method_display(), d.get_status_display(), d.amount, _date(d.paid_at)]

    def person(self, d):
        return d.name, d.reference


class PledgesSource(Source):
    key, title, area, nav_key = "pledges", "Pledges", "giving", "giving"
    back_name, back_label = "dashboard:pledges", "Plain list"
    has_campaign = True
    statuses = PLEDGE_STATUS
    search_fields = ["name", "email", "phone", "reference"]
    headers = ["Reference", "Name", "Email", "Phone", "Form 4 / Year 10", "A-level / Year 12-13", "Campaign", "How", "Status", "Amount TSh", "Pledged on"]
    money_columns = (10,)

    def queryset(self):
        return Pledge.objects.select_related("campaign", "user__profile__olevel_school", "user__profile__alevel_school").order_by("-created_at")

    def row(self, p):
        prof = _profile(p.user)
        return [p.reference, p.name, p.email, p.phone, _school_year(prof, "olevel"), _school_year(prof, "alevel"), p.campaign.title,
                p.get_channel_display(), p.get_status_display(), p.amount, _date(p.created_at)]

    def person(self, p):
        return p.name, p.reference

    def link(self, p):
        return reverse("dashboard:pledges") + f"?q={p.reference}"


class JobsSource(Source):
    key, title, area, nav_key = "jobs", "Job applications", "content", "applications"
    back_name, back_query, back_label = "dashboard:applications", "?tab=jobs", "Plain list"
    prefix = "applicant__profile__"
    statuses = APPLICATION_STATUS
    search_fields = ["applicant__first_name", "applicant__last_name", "applicant__email", "job__title", "job__workplace"]
    headers = ["Name", "Email", "Phone", "Form 4 / Year 10", "A-level / Year 12-13", "Job", "Workplace", "Status", "Applied on"]

    def queryset(self):
        return JobApplication.objects.select_related("job", "applicant__profile__olevel_school", "applicant__profile__alevel_school").order_by("-created_at")

    def row(self, a):
        p = _profile(a.applicant)
        return [a.applicant.get_full_name(), a.applicant.email, a.applicant.phone, _school_year(p, "olevel"), _school_year(p, "alevel"),
                a.job.title, a.job.workplace, a.get_status_display(), _date(a.created_at)]

    def person(self, a):
        return _person(a.applicant)[0], a.job.title

    def link(self, a):
        p = _profile(a.applicant)
        return reverse("dashboard:member_detail", args=[p.pk]) if p and p.member_id else None


class MentoringSource(Source):
    key, title, area, nav_key = "mentoring", "Mentoring requests", "content", "applications"
    back_name, back_query, back_label = "dashboard:applications", "?tab=mentoring", "Plain list"
    prefix = "mentee__profile__"
    statuses = REQUEST_STATUS
    search_fields = ["mentee__first_name", "mentee__last_name", "mentee__email", "mentor__first_name", "mentor__last_name", "topic"]
    headers = ["Mentee", "Email", "Phone", "Form 4 / Year 10", "A-level / Year 12-13", "Mentor", "Topic", "Status", "Asked on"]

    def queryset(self):
        return MentorRequest.objects.select_related("mentor", "mentee__profile__olevel_school", "mentee__profile__alevel_school").order_by("-created_at")

    def row(self, m):
        p = _profile(m.mentee)
        return [m.mentee.get_full_name(), m.mentee.email, m.mentee.phone, _school_year(p, "olevel"), _school_year(p, "alevel"),
                m.mentor.get_full_name(), m.topic, m.get_status_display(), _date(m.created_at)]

    def person(self, m):
        return _person(m.mentee)[0], f"With {m.mentor.get_full_name()}"

    def link(self, m):
        p = _profile(m.mentee)
        return reverse("dashboard:member_detail", args=[p.pk]) if p and p.member_id else None


class MentorsSource(Source):
    key, title, area, nav_key = "mentors", "Mentors", "content", "applications"
    back_name, back_query, back_label = "dashboard:applications", "?tab=mentoring", "Mentoring requests"
    prefix = "mentor__profile__"
    statuses = [("open", "Taking mentees"), ("closed", "Not taking mentees")]
    search_fields = ["mentor__first_name", "mentor__last_name", "mentor__email", "topics"]
    headers = ["Mentor", "Email", "Phone", "Form 4 / Year 10", "A-level / Year 12-13", "Topics", "How", "Places a month", "Taking mentees"]

    def queryset(self):
        return MentorOffer.objects.filter(mentor__is_active=True).select_related("mentor__profile__olevel_school", "mentor__profile__alevel_school").order_by("mentor__first_name")

    def with_status(self, qs, status):
        return qs.filter(is_open=status == "open")

    def row(self, o):
        p = _profile(o.mentor)
        return [o.mentor.get_full_name(), o.mentor.email, o.mentor.phone, _school_year(p, "olevel"), _school_year(p, "alevel"),
                o.topics, o.get_mode_display(), o.places, "Yes" if o.is_open else "No"]

    def person(self, o):
        return _person(o.mentor)[0], o.topics

    def status_text(self, o):
        return "Taking mentees" if o.is_open else "Not taking mentees"

    def link(self, o):
        p = _profile(o.mentor)
        return reverse("dashboard:member_detail", args=[p.pk]) if p and p.member_id else None


SOURCES = {s.key: s for s in (MembersSource, DonationsSource, PledgesSource, JobsSource, MentoringSource, MentorsSource)}


def get_source(slug):
    if slug.startswith("event-"):
        return EventSource(slug[len("event-"):])
    if slug in SOURCES:
        return SOURCES[slug]()
    raise Http404


def campaign_choices():
    return list(Campaign.objects.order_by("-created_at").values_list("pk", "title"))


# ─────────────────────────────────────────────────────────────
# EXCEL
# One school gives one workbook with a sheet for each class year.
# All schools give a zip with a folder for each school holding its
# workbook, except event registrations, which fit in one workbook with a
# sheet for each school and class.
# ─────────────────────────────────────────────────────────────
def _grouped(source, qs, school_ids):
    """Rows of the export grouped by school, then by class year."""
    groups = defaultdict(lambda: defaultdict(list))
    wanted = set(school_ids)
    places = {pk: rest for pk, *rest in _places(qs, source.prefix)}
    for obj in qs:
        os, oy, als, ay = places.get(obj.pk, (None, None, None, None))
        schools = [s for s in dict.fromkeys((os, als)) if s] or [NO_SCHOOL]
        for s in schools:
            if s not in wanted:
                continue
            year = class_year(os, oy, als, ay, s)[0] if s != NO_SCHOOL else NO_SCHOOL
            if year is not None:
                groups[s][year].append(source.row(obj))
    return groups


def _school_label(school_id, schools):
    return schools[school_id].name if school_id in schools else "Not linked to a school"


def _sheets(source, school_id, years, schools):
    name = _school_label(school_id, schools)
    out = []
    for year in sorted(years, reverse=True):
        label = f"{name}_{year}" if year != NO_SCHOOL else name
        title = f"{name}, class of {year}" if year != NO_SCHOOL else name
        out.append((label, f"{source.title}: {title}", source.headers, years[year]))
    return out


def safe_name(text):
    return "".join(ch for ch in text if ch.isalnum() or ch in " ._-").strip() or "export"


def export(source, qs, school_choice, notes):
    """Returns (bytes, filename, kind) where kind is 'xlsx' or 'zip'."""
    schools = {s.pk: s for s in School.objects.all()}
    stamp = timezone.localdate().strftime("%Y-%m-%d")
    if school_choice != "all":
        sid = int(school_choice)
        groups = _grouped(source, qs, [sid])
        data = build_book(_sheets(source, sid, groups.get(sid, {}), schools), notes=notes, money_columns=source.money_columns)
        return data, f"{source.title} {_school_label(sid, schools)} {stamp}.xlsx", "xlsx"
    ids = list(schools) + [NO_SCHOOL]
    groups = _grouped(source, qs, ids)
    order = sorted((s for s in groups if s != NO_SCHOOL), key=lambda s: (schools[s].order, schools[s].name)) + ([NO_SCHOOL] if NO_SCHOOL in groups else [])
    if source.all_in_one_book:
        sheets = [sheet for sid in order for sheet in _sheets(source, sid, groups[sid], schools)]
        return build_book(sheets, notes=notes, money_columns=source.money_columns), f"{source.title} {stamp}.xlsx", "xlsx"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for sid in order:
            folder = safe_name(_school_label(sid, schools))
            book = build_book(_sheets(source, sid, groups[sid], schools), notes=notes, money_columns=source.money_columns)
            z.writestr(f"{folder}/{safe_name(source.title)} {folder}.xlsx", book)
    return buffer.getvalue(), f"{source.title} all schools {stamp}.zip", "zip"
