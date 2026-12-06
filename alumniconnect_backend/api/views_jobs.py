import json

from django.db import transaction
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from alumniconnect.queries import match_words
from assessments.forms import TestForm
from assessments.models import Question, Test, TestInvite
from hiring.screening import stars
from hiring.views import STAGES, _needs_scoring, can_hire, rescore, run_action, save_marks
from jobs.models import APPLICATION_STATUS, Job, JobApplication, SavedJob
from messaging.models import can_message
from portal.views_jobs import (FILTERS, MemberJobForm, _annotated, _open_jobs, apply_to_job, cv_response, delete_job, filtered_jobs, save_member_job,
                               viewable_jobs, withdraw_application)
from scheduling.forms import SessionForm, read_slots
from scheduling.models import Session
from scheduling.services import cancel_session, save_session

from . import serial
from .base import fail, form_fail, ok, page_of


# ─────────────────────────────────────────────────────────────
# JOBS
# ─────────────────────────────────────────────────────────────
@api_view(["GET"])
def jobs(request):
    user, f = request.user, request.query_params.get("f", "all")
    f = f if f in dict(FILTERS) else "all"
    q = (request.query_params.get("q") or "").strip()[:80]
    qs = filtered_jobs(user, f)
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(workplace__icontains=q) | Q(location__icontains=q))
    page, meta = page_of(request, _annotated(qs, user).order_by("-created_at", "-pk"))
    return ok({"jobs": [serial.job(request, j, user) for j in page.object_list], "filters": [{"key": k, "label": label} for k, label in FILTERS],
               "can_post": can_hire(user), **meta})


@api_view(["GET", "DELETE"])
def job_detail(request, pk):
    user = request.user
    if request.method == "DELETE":
        job = get_object_or_404(Job, pk=pk, owner=user)
        delete_job(job, user)
        return ok(message="Job deleted.")
    job = get_object_or_404(_annotated(viewable_jobs(user), user), pk=pk)
    applied = JobApplication.objects.filter(job=job, applicant=user).first()
    return ok({"job": serial.job(request, job, user), "applied": serial.application(request, applied) if applied else None,
               "can_message_owner": bool(job.owner and job.owner != user and can_message(user, job.owner)),
               "saved_cv": user.profile.cv_name if user.profile.cv else ""})


@api_view(["POST"])
def job_save(request, pk):
    job = get_object_or_404(_open_jobs(), pk=pk)
    obj, created = SavedJob.objects.get_or_create(job=job, user=request.user)
    if not created:
        obj.delete()
    return ok({"on": created}, "Job saved." if created else "Removed from saved jobs.")


@api_view(["POST", "DELETE"])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def job_apply(request, pk):
    if request.method == "DELETE":
        withdraw_application(get_object_or_404(JobApplication, job_id=pk, applicant=request.user))
        return ok(message="Your application is withdrawn.")
    job = get_object_or_404(_open_jobs().select_related("owner"), pk=pk)
    done, message = apply_to_job(request.user, job, request.data, request.FILES)
    return ok(message=message) if done else fail(message)


@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def job_save_form(request, pk=None):
    """Posting and editing a job. Only members who turned on job posting can post."""
    if not can_hire(request.user):
        return fail("Turn on job posting in your settings to share jobs.", 403)
    job = get_object_or_404(Job.objects.exclude(status="removed"), pk=pk, owner=request.user) if pk else None
    form = MemberJobForm(request.data, request.FILES, instance=job)
    if not form.is_valid():
        return form_fail(form)
    obj, message = save_member_job(request.user, form, job)
    if obj is None:
        return fail(message, 429)
    return ok({"job": serial.job(request, obj, request.user)}, message, 200 if job else 201)


@api_view(["POST"])
def job_toggle(request, pk):
    job = get_object_or_404(Job.objects.exclude(status="removed"), pk=pk, owner=request.user)
    job.status = "closed" if job.status == "open" else "open"
    job.save(update_fields=["status", "updated_at"])
    return ok({"status": job.status}, "Job closed." if job.status == "closed" else "Job open again.")


@api_view(["GET"])
def cv_file(request, pk):
    application = get_object_or_404(JobApplication.objects.select_related("job", "applicant"), pk=pk)
    if (request.user.pk not in (application.applicant_id, application.job.owner_id) and not request.user.is_superuser) or not application.cv:
        return fail("Not found.", 404)
    return cv_response(application)


# ─────────────────────────────────────────────────────────────
# HIRING AND CV SCREENING
# ─────────────────────────────────────────────────────────────
def _my_job(request, pk):
    qs = Job.objects.exclude(status="removed")
    if not request.user.is_superuser:
        qs = qs.filter(owner=request.user)
    return get_object_or_404(qs, pk=pk)


def _guard(request):
    return None if can_hire(request.user) else fail("Turn on job posting in your settings to post jobs and screen CVs.", 403)


@api_view(["GET"])
def hiring(request):
    blocked = _guard(request)
    if blocked:
        return blocked
    user = request.user
    view = request.query_params.get("view", "")
    if view == "interviews":
        page, meta = page_of(request, match_words(Session.objects.filter(owner=user, job__isnull=False), request.query_params.get("q", ""), "title", "job__title").select_related("job", "owner__profile").order_by("-created_at", "-pk"))
        return ok({"sessions": [serial.session(request, s, user) for s in page.object_list], **meta})
    if view == "tests":
        page, meta = page_of(request, match_words(Test.objects.filter(owner=user), request.query_params.get("q", ""), "title", "job__title").select_related("job")
                             .annotate(n=Count("invites"), done=Count("invites", filter=Q(invites__status="submitted"))).order_by("-created_at", "-pk"))
        return ok({"tests": [{"id": t.pk, "title": t.title, "job": t.job.title if t.job_id else "", "minutes": t.minutes, "invited": t.n, "done": t.done}
                             for t in page.object_list], **meta})
    jobs, meta = page_of(request, match_words(Job.objects.filter(owner=user).exclude(status="removed"), request.query_params.get("q", ""), "title", "workplace", "location")
                         .annotate(n=Count("applications", distinct=True), avg=Avg("applications__score"),
                                   short=Count("applications", filter=Q(applications__status__in=["shortlisted", "interview", "offered", "hired"]), distinct=True))
                         .order_by("-created_at", "-pk"))
    sessions = Session.objects.filter(owner=user, job__isnull=False).select_related("job", "owner__profile").order_by("-created_at")[:20]
    tests = Test.objects.filter(owner=user).select_related("job").annotate(n=Count("invites"), done=Count("invites", filter=Q(invites__status="submitted")))[:20]
    return ok({
        **meta,
        "jobs": [{**serial.job(request, j, user), "applicants": j.n, "moved_on": j.short, "average": round(j.avg or 0)} for j in jobs.object_list],
        "sessions": [serial.session(request, s, user) for s in sessions],
        "tests": [{"id": t.pk, "title": t.title, "job": t.job.title if t.job_id else "", "minutes": t.minutes, "invited": t.n, "done": t.done} for t in tests],
    })


@api_view(["GET", "POST"])
def board(request, pk):
    """Applicants ranked by how well their CV matches the job. POST acts on the chosen ones."""
    blocked = _guard(request)
    if blocked:
        return blocked
    job = _my_job(request, pk)
    if request.method == "POST":
        if request.data.get("action") == "rescore":
            rescore(job)
            return ok(message="Scores updated.")
        ids = [int(i) for i in request.data.get("ids", []) if str(i).isdigit()] if isinstance(request.data.get("ids"), list) else []
        apps = list(job.applications.filter(pk__in=ids).select_related("applicant"))
        if not apps:
            return fail("Choose at least one applicant.")
        done, message = run_action(job, apps, str(request.data.get("action", "")), request.data, request.user)
        return ok(message=message) if done else fail(message)
    if _needs_scoring(job):
        rescore(job)
    g = request.query_params
    stage = g.get("stage", "all") if g.get("stage", "all") in dict(STAGES) else "all"
    try:
        min_score = max(0, min(100, int(g.get("min", 0))))
    except ValueError:
        min_score = 0
    qs = job.applications.select_related("applicant__profile__olevel_school", "applicant__profile__alevel_school")
    if stage != "all":
        qs = qs.filter(status=stage)
    if min_score:
        qs = qs.filter(score__gte=min_score)
    qs = match_words(qs, g.get("q", ""), "applicant__first_name", "applicant__last_name", "note")
    qs = qs.order_by("-created_at", "-pk") if g.get("sort") == "date" else qs.order_by("-score", "-created_at", "-pk")
    counts = dict(job.applications.values_list("status").annotate(n=Count("id")))
    page, meta = page_of(request, qs)
    return ok({
        **meta,
        "job": serial.job(request, job, request.user),
        "applicants": [{**serial.application(request, a, with_cv=True), "stars": stars(a.score)} for a in page.object_list],
        "stages": [{"key": k, "label": label, "count": counts.get(k, 0) if k != "all" else sum(counts.values())} for k, label in STAGES],
        "statuses": [{"key": k, "label": label} for k, label in APPLICATION_STATUS],
        "sessions": [serial.session(request, s, request.user) for s in job.sessions.filter(cancelled_at__isnull=True).select_related("owner__profile", "job")],
        "tests": [{"id": t.pk, "title": t.title, "minutes": t.minutes} for t in job.tests.all()],
        "reports": {"pdf": f"/portal/hiring/jobs/{job.pk}/export.pdf", "excel": f"/portal/hiring/jobs/{job.pk}/export.excel"},
    })


def _session_payload(request, s):
    invites = s.invites.select_related("user__profile", "slot")
    return {"session": serial.session(request, s, request.user), "slots": [serial.slot(x) for x in s.slots_with_counts()],
            "invites": [{"id": i.pk, "member": serial.person(request, i.user), "status": i.status, "slot": serial.slot(i.slot, 0) if i.slot_id else None} for i in invites],
            "reports": {"pdf": f"{_web_path(s)}?export=pdf", "excel": f"{_web_path(s)}?export=excel"}}


def _web_path(s):
    return f"/portal/hiring/interviews/{s.pk}/" if s.job_id else f"/portal/mentorship/programmes/{s.pk}/"


def _slot_post(data):
    """The app sends slots as a list of {day, start, end, places}; the shared reader expects form lists."""
    from django.http import QueryDict

    post = QueryDict(mutable=True)
    for row in data.get("slots", []) if isinstance(data.get("slots"), list) else []:
        if isinstance(row, dict):
            post.appendlist("slot_day", str(row.get("day", "")))
            post.appendlist("slot_start", str(row.get("start", "")))
            post.appendlist("slot_end", str(row.get("end", "")))
            post.appendlist("slot_cap", str(row.get("places", "1")))
    return post


@api_view(["POST"])
def interview_save(request, pk, session_pk=None):
    blocked = _guard(request)
    if blocked:
        return blocked
    job = _my_job(request, pk)
    s = get_object_or_404(Session, pk=session_pk, job=job, cancelled_at__isnull=True) if session_pk else None
    form = SessionForm(request.data, instance=s)
    slots, slot_error = read_slots(_slot_post(request.data))
    if not form.is_valid():
        return form_fail(form)
    if slot_error:
        return fail(slot_error, fields={"slots": [slot_error]})
    obj = save_session(form, slots, s.owner if s else request.user, "interview", job)
    return ok(_session_payload(request, obj), "Interview saved." if s else "Interview saved. Choose applicants on the board to invite them.", 200 if s else 201)


def _session(request, pk):
    s = get_object_or_404(Session.objects.select_related("job", "owner__profile"), pk=pk, job__isnull=False)
    if not request.user.is_superuser and s.owner_id != request.user.pk:
        return None
    return s


@api_view(["GET", "DELETE"])
def interview(request, pk):
    s = _session(request, pk)
    if s is None:
        return fail("Not found.", 404)
    if request.method == "DELETE":
        if not s.cancelled_at:
            cancel_session(s, request.user)
        s.delete()
        return ok(message="Interview deleted.")
    return ok(_session_payload(request, s))


@api_view(["POST"])
def interview_cancel(request, pk):
    s = _session(request, pk)
    if s is None:
        return fail("Not found.", 404)
    if not s.cancelled_at:
        cancel_session(s, request.user)
    return ok(message="The interview is cancelled and everyone invited is told.")


@api_view(["POST"])
def test_save(request, pk, test_pk=None):
    """A test is written as a list of questions: {kind: choice|short, text, choices, answer, points}."""
    blocked = _guard(request)
    if blocked:
        return blocked
    job = _my_job(request, pk)
    test = get_object_or_404(Test, pk=test_pk, job=job) if test_pk else None
    if test and test.invites.exclude(status="invited").exists():
        return fail("Someone has already started this test, so its questions can no longer change.")
    data = {k: request.data.get(k, "") for k in ("title", "instructions", "minutes", "closes_at")}
    data["questions_json"] = json.dumps(request.data.get("questions", []))
    form = TestForm(data, instance=test)
    if not form.is_valid():
        return form_fail(form)
    with transaction.atomic():
        obj = form.save(commit=False)
        obj.job = job
        if not obj.owner_id:
            obj.owner = request.user
        obj.save()
        obj.questions.all().delete()
        Question.objects.bulk_create([Question(test=obj, order=i, **q) for i, q in enumerate(form.cleaned_data["questions_json"])])
    return ok({"test": _test_payload(request, obj)}, "Test saved. Choose applicants on the board and send it to them.", 200 if test else 201)


def _test_payload(request, t):
    invites = sorted(t.invites.select_related("user__profile"), key=lambda i: (i.score is None, -(i.score or 0)))
    return {
        "id": t.pk, "title": t.title, "instructions": t.instructions, "minutes": t.minutes, "closes_at": serial.stamp(t.closes_at),
        "max_score": t.max_score, "job": {"id": t.job_id, "title": t.job.title} if t.job_id else None,
        "locked": any(i.status != "invited" for i in invites),
        "questions": [{"id": q.pk, "kind": q.kind, "text": q.text, "choices": q.choices, "answer": q.answer, "points": q.points} for q in t.questions.all()],
        "results": [{"id": i.pk, "member": serial.person(request, i.user), "status": i.status, "score": i.score, "needs_marking": i.needs_marking,
                     "submitted_at": serial.stamp(i.submitted_at)} for i in invites],
        "reports": {"pdf": f"/portal/hiring/tests/{t.pk}/?export=pdf", "excel": f"/portal/hiring/tests/{t.pk}/?export=excel"},
    }


@api_view(["GET", "DELETE"])
def test_detail(request, pk):
    t = get_object_or_404(Test.objects.select_related("job"), pk=pk)
    if not request.user.is_superuser and t.owner_id != request.user.pk:
        return fail("Not found.", 404)
    if request.method == "DELETE":
        t.delete()
        return ok(message="Test deleted.")
    return ok({"test": _test_payload(request, t)})


@api_view(["GET", "POST"])
def marking(request, pk):
    invite = get_object_or_404(TestInvite.objects.select_related("test", "user__profile"), pk=pk)
    if not request.user.is_superuser and invite.test.owner_id != request.user.pk:
        return fail("Not found.", 404)
    answers = {a.question_id: a for a in invite.answers.all()}
    items = [(q, answers.get(q.pk)) for q in invite.test.questions.all()]
    if request.method == "POST":
        save_marks(invite, items, {f"points_{k}": str(v) for k, v in (request.data.get("points") or {}).items()} if isinstance(request.data.get("points"), dict) else {})
        invite.refresh_from_db()
    return ok({"member": serial.person(request, invite.user), "score": invite.score, "max_score": invite.test.max_score, "needs_marking": invite.needs_marking,
               "answers": [{"question": q.pk, "kind": q.kind, "text": q.text, "points": q.points, "choices": q.choices, "answer": q.answer,
                            "chosen": a.choice if a else None, "written": a.text if a else "", "given": a.points if a else None} for q, a in items],
               "checked_at": serial.stamp(timezone.now())}, "Marks saved." if request.method == "POST" else "")
