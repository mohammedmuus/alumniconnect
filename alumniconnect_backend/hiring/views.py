from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Avg, Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from alumniconnect.branding import build_pdf, build_workbook, pdf_table, pdf_title, styles
from alumniconnect.queries import keep, match_words
from assessments.forms import TestForm
from assessments.models import Question, Test, TestInvite
from assessments.services import mark, send_test_invites
from dashboard.access import excel, pdf
from jobs.models import APPLICATION_STATUS, Job, JobApplication
from notifications.models import notify
from scheduling.forms import SessionForm, read_slots
from scheduling.models import Session
from scheduling.services import cancel_session, save_session, send_invites, session_rows

from .screening import read_text, score_job, stars

STAGES = [("all", "All")] + [(k, label) for k, label in APPLICATION_STATUS]


def can_hire(user):
    return user.is_superuser or getattr(getattr(user, "profile", None), "posts_jobs", False)


def _my_job(request, pk):
    """The poster's own job. Super admins may open any job."""
    qs = Job.objects.exclude(status="removed")
    if not request.user.is_superuser:
        qs = qs.filter(owner=request.user)
    return get_object_or_404(qs, pk=pk)


def _guard(request):
    if not can_hire(request.user):
        return render(request, "portal_switch.html", {"nav_key": "hiring", "what": "jobs", "title": "Hiring and CV screening",
                                                      "text": "Turn on job posting in your settings to post jobs and screen the CVs you receive."})
    return None


# ─────────────────────────────────────────────────────────────
# SCORING
# CVs are read once and scored again whenever the job or the
# shortlist changes, so the order keeps learning from each choice.
# ─────────────────────────────────────────────────────────────
def rescore(job):
    apps = list(job.applications.all())
    for a in apps:
        if a.cv and not a.cv_text:
            try:
                with a.cv.open("rb") as handle:
                    a.cv_text = read_text(handle, a.cv.name)
            except (FileNotFoundError, OSError):
                a.cv_text = ""
            a.save(update_fields=["cv_text"])
    now = timezone.now()
    for pk, (score, detail) in score_job(job, apps).items():
        JobApplication.objects.filter(pk=pk).update(score=score, score_detail=detail, scored_at=now)


def _needs_scoring(job):
    return job.applications.filter(Q(scored_at__isnull=True) | Q(scored_at__lt=job.updated_at)).exists()


# ─────────────────────────────────────────────────────────────
# HIRING HOME
# ─────────────────────────────────────────────────────────────
def home(request):
    blocked = _guard(request)
    if blocked:
        return blocked
    q = request.GET.get("q", "").strip()[:80]
    jobs = (match_words(Job.objects.filter(owner=request.user).exclude(status="removed"), q, "title", "workplace", "location")
            .annotate(n=Count("applications", distinct=True),
                      short=Count("applications", filter=Q(applications__status__in=["shortlisted", "interview", "offered", "hired"]), distinct=True),
                      avg=Avg("applications__score"))
            .order_by("-created_at", "-pk"))
    sessions = (match_words(Session.objects.filter(owner=request.user, job__isnull=False), q, "title", "job__title")
                .select_related("job").annotate(n=Count("invites")).order_by("-created_at", "-pk"))
    tests = match_words(Test.objects.filter(owner=request.user), q, "title", "job__title").select_related("job").annotate(n=Count("invites")).order_by("-created_at", "-pk")
    g = request.GET
    return render(request, "hiring_home.html", {"jobs": Paginator(jobs, 12).get_page(g.get("page")), "sessions": Paginator(sessions, 8).get_page(g.get("spage")),
                                                "tests": Paginator(tests, 8).get_page(g.get("tpage")), "q": q, "keep": keep(q=q), "nav_key": "hiring"})


def board(request, pk):
    blocked = _guard(request)
    if blocked:
        return blocked
    job = _my_job(request, pk)
    if _needs_scoring(job):
        rescore(job)
    stage = request.GET.get("stage", "all")
    stage = stage if stage in dict(STAGES) else "all"
    try:
        min_score = max(0, min(100, int(request.GET.get("min", 0))))
    except ValueError:
        min_score = 0
    sort = "date" if request.GET.get("sort") == "date" else "score"
    qs = job.applications.select_related("applicant__profile__olevel_school", "applicant__profile__alevel_school")
    if stage != "all":
        qs = qs.filter(status=stage)
    if min_score:
        qs = qs.filter(score__gte=min_score)
    qs = qs.order_by("-created_at") if sort == "date" else qs.order_by("-score", "-created_at")
    rows = list(qs)
    for a in rows:
        a.stars = stars(a.score)
    counts = dict(job.applications.values_list("status").annotate(n=Count("id")))
    context = {
        "job": job, "rows": rows, "stage": stage, "stages": [(k, label, counts.get(k, 0) if k != "all" else sum(counts.values())) for k, label in STAGES],
        "min_score": min_score, "sort": sort, "statuses": APPLICATION_STATUS,
        "sessions": job.sessions.filter(cancelled_at__isnull=True), "tests": job.tests.all(), "nav_key": "hiring",
    }
    return render(request, "hiring_board.html", context)


@require_POST
def act(request, pk):
    """Bulk actions on the chosen applicants: move them to a stage, invite them to an interview or a test."""
    job = _my_job(request, pk)
    ids = [i for i in request.POST.getlist("ids") if i.isdigit()]
    apps = list(job.applications.filter(pk__in=ids).select_related("applicant"))
    back = request.POST.get("back") or reverse("hiring:board", args=[pk])
    back = back if back.startswith("/portal/hiring/") else reverse("hiring:board", args=[pk])
    action = request.POST.get("action", "")
    if action == "rescore":
        rescore(job)
        messages.success(request, "Scores updated.")
        return redirect(back)
    if not apps:
        messages.error(request, "Choose at least one applicant.")
        return redirect(back)
    ok, text = run_action(job, apps, action, request.POST, request.user)
    (messages.success if ok else messages.error)(request, text)
    return redirect(back)


def run_action(job, apps, action, post, by):
    """Moves the chosen applicants to a stage or invites them. Used by the poster and by management. Returns (ok, message)."""
    note = (post.get("message") or "").strip()[:800]
    if action == "move":
        action = post.get("stage_to", "")
        if action not in dict(APPLICATION_STATUS):
            action = ""
    if action in dict(APPLICATION_STATUS):
        label = dict(APPLICATION_STATUS)[action].lower()
        changed = 0
        for a in apps:
            if a.status != action:
                a.status = action
                a.save(update_fields=["status"])
                changed += 1
                notify(a.applicant, "job", f"Your application for {job.title} is now: {label}.", reverse("portal:job", args=[job.pk]), actor=by,
                       email_subject=f"Update on {job.title}", email_lines=[f"Your application for {job.title} at {job.workplace} is now: {label}."] + ([note] if note else []))
        return True, f"{changed} applicant{'s' if changed != 1 else ''} moved to {label}."
    if action == "invite_interview":
        session = get_object_or_404(Session, pk=post.get("session"), job=job, cancelled_at__isnull=True)
        sent = send_invites(session, [a.applicant for a in apps], session.owner, note)
        job.applications.filter(pk__in=[a.pk for a in apps], status__in=["received", "shortlisted"]).update(status="interview")
        return True, f"Invitation sent to {sent} applicant{'s' if sent != 1 else ''}." if sent else "They were already invited."
    if action == "invite_test":
        test = get_object_or_404(Test, pk=post.get("test"), job=job)
        sent = send_test_invites(test, [a.applicant for a in apps], test.owner, note)
        return True, f"Test sent to {sent} applicant{'s' if sent != 1 else ''}." if sent else "They already have this test."
    return False, "Choose what to do."


def export(request, pk, kind):
    return applicants_report(_my_job(request, pk), kind)


def applicants_report(job, kind):
    """The ranked applicants of one job as a branded PDF or Excel file."""
    if _needs_scoring(job):
        rescore(job)
    rows = list(job.applications.select_related("applicant__profile").order_by("-score", "-created_at"))
    headers = ["Rank", "Name", "Member ID", "Email", "Score", "Stars", "Stage", "Skills found", "Skills missing", "Years", "Education", "Applied"]
    data = []
    for i, a in enumerate(rows, 1):
        d = a.score_detail or {}
        data.append([i, a.applicant.get_full_name(), a.applicant.profile.member_id or "", a.applicant.email, a.score or 0, stars(a.score),
                     a.get_status_display(), ", ".join(d.get("matched", [])), ", ".join(d.get("missing", [])), d.get("years", 0),
                     d.get("education", ""), timezone.localtime(a.created_at).strftime("%d %b %Y")])
    title = f"{job.title} applicants"
    if kind == "excel":
        return excel(build_workbook("Applicants", headers, data, notes=[job.title, job.workplace, "Ranked by match score out of 100"]), f"{title}.xlsx")
    if kind != "pdf":
        raise Http404()
    s = styles()
    meta = f"{job.workplace}, {job.location}. {len(rows)} applicant{'s' if len(rows) != 1 else ''}. Ranked by match score out of 100."
    pick = [0, 1, 2, 4, 6, 7, 9, 10]
    head = [headers[i] for i in pick]
    widths = [34, 130, 70, 44, 70, 250, 40, 110]
    story = pdf_title(title, meta) + [pdf_table([head] + [[str(row[i]) for i in pick] for row in data], widths, s)]
    return pdf(build_pdf(title, story, wide=True), f"{title}.pdf")


# ─────────────────────────────────────────────────────────────
# INTERVIEWS
# ─────────────────────────────────────────────────────────────
def session_form(request, pk, session_pk=None):
    job = _my_job(request, pk)
    session = get_object_or_404(Session, pk=session_pk, job=job) if session_pk else None
    form = SessionForm(request.POST or None, instance=session)
    slot_error = ""
    if request.method == "POST":
        slots, slot_error = read_slots(request.POST)
        if form.is_valid() and not slot_error:
            obj = save_session(form, slots, request.user, "interview", job)
            messages.success(request, "Interview saved. Choose applicants on the board and invite them.")
            return redirect("hiring:session", pk=obj.pk)
    rows = [(timezone.localtime(s.starts_at), timezone.localtime(s.ends_at), s.capacity) for s in session.slots.all()] if session else []
    return render(request, "hiring_session_form.html", {"form": form, "job": job, "session": session, "slot_rows": rows, "slot_error": slot_error, "nav_key": "hiring"})


def session_view(request, pk):
    session = get_object_or_404(Session.objects.select_related("job"), pk=pk, job__isnull=False)
    if not request.user.is_superuser and session.owner_id != request.user.pk:
        raise Http404()
    invites = session.invites.select_related("user__profile", "slot")
    export_kind = request.GET.get("export")
    if export_kind in ("excel", "pdf"):
        headers, data = session_rows(session)
        title = f"{session.title} schedule"
        if export_kind == "excel":
            return excel(build_workbook("Schedule", headers, data, notes=[session.title, session.job.title]), f"{title}.xlsx")
        where = session.meeting_link if session.is_online else session.venue
        story = pdf_title(title, f"{session.job.title}. {session.get_mode_display()}: {where}.") + [pdf_table([headers] + data, [130, 70, 150, 90, 100, 150], styles())]
        return pdf(build_pdf(title, story, wide=True), f"{title}.pdf")
    return render(request, "hiring_session.html", {"session": session, "invites": invites, "slots": session.slots_with_counts(), "nav_key": "hiring"})


@require_POST
def session_cancel(request, pk):
    session = get_object_or_404(Session, pk=pk, job__isnull=False)
    if not request.user.is_superuser and session.owner_id != request.user.pk:
        raise Http404()
    cancel_session(session, request.user)
    messages.success(request, "The interview is cancelled and everyone invited is told.")
    return redirect("hiring:board", pk=session.job_id)


@require_POST
def session_delete(request, pk):
    session = get_object_or_404(Session, pk=pk, job__isnull=False)
    if not request.user.is_superuser and session.owner_id != request.user.pk:
        raise Http404()
    if not session.cancelled_at:
        cancel_session(session, request.user)
    job_id = session.job_id
    session.delete()
    messages.success(request, "Interview deleted.")
    return redirect("hiring:board", pk=job_id)


# ─────────────────────────────────────────────────────────────
# APTITUDE TESTS
# ─────────────────────────────────────────────────────────────
def test_form(request, pk, test_pk=None):
    job = _my_job(request, pk)
    test = get_object_or_404(Test, pk=test_pk, job=job) if test_pk else None
    if test and test.invites.exclude(status="invited").exists():
        messages.error(request, "Someone has already started this test, so its questions can no longer change.")
        return redirect("hiring:test", pk=test.pk)
    form = TestForm(request.POST or None, instance=test)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            obj = form.save(commit=False)
            obj.job = job
            if not obj.owner_id:
                obj.owner = request.user
            obj.save()
            obj.questions.all().delete()
            Question.objects.bulk_create([Question(test=obj, order=i, **q) for i, q in enumerate(form.cleaned_data["questions_json"])])
        messages.success(request, "Test saved. Choose applicants on the board and send it to them.")
        return redirect("hiring:test", pk=obj.pk)
    existing = [{"text": q.text, "kind": q.kind, "choices": q.choices, "answer": q.answer, "points": q.points} for q in test.questions.all()] if test else []
    return render(request, "hiring_test_form.html", {"form": form, "job": job, "test": test, "existing": existing, "nav_key": "hiring"})


def test_view(request, pk):
    test = get_object_or_404(Test.objects.select_related("job"), pk=pk)
    if not request.user.is_superuser and test.owner_id != request.user.pk:
        raise Http404()
    invites = list(test.invites.select_related("user__profile"))
    max_score = test.max_score
    export_kind = request.GET.get("export")
    if export_kind in ("excel", "pdf"):
        headers = ["Rank", "Name", "Member ID", "Status", "Score", "Out of", "Sent in"]
        ranked = sorted(invites, key=lambda i: (i.score is None, -(i.score or 0)))
        data = [[n, i.user.get_full_name(), i.user.profile.member_id or "", i.get_status_display() + (" (marking)" if i.needs_marking else ""),
                 i.score if i.score is not None else "", max_score, timezone.localtime(i.submitted_at).strftime("%d %b %Y %H:%M") if i.submitted_at else ""]
                for n, i in enumerate(ranked, 1)]
        title = f"{test.title} results"
        if export_kind == "excel":
            return excel(build_workbook("Results", headers, data, notes=[test.title, test.job.title if test.job else ""]), f"{title}.xlsx")
        story = pdf_title(title, f"{test.job.title if test.job else ''}. {len(invites)} invited. Marked out of {max_score}.") + [pdf_table([headers] + [[str(v) for v in r] for r in data], [36, 160, 80, 120, 50, 50, 110], styles())]
        return pdf(build_pdf(title, story), f"{title}.pdf")
    return render(request, "hiring_test.html", {"test": test, "invites": invites, "max_score": max_score, "questions": test.questions.all(), "nav_key": "hiring"})


def test_marking(request, pk):
    """The poster reads one person's answers and gives points to short answers."""
    invite = get_object_or_404(TestInvite.objects.select_related("test", "user"), pk=pk)
    if not request.user.is_superuser and invite.test.owner_id != request.user.pk:
        raise Http404()
    answers = {a.question_id: a for a in invite.answers.all()}
    items = [(q, answers.get(q.pk)) for q in invite.test.questions.all()]
    if request.method == "POST":
        save_marks(invite, items, request.POST)
        messages.success(request, "Marks saved.")
        return redirect("hiring:test", pk=invite.test_id)
    return render(request, "hiring_marking.html", {"invite": invite, "items": items, "nav_key": "hiring"})


def save_marks(invite, items, post):
    """Points for short answers, never above what the question is worth."""
    for q, a in items:
        if q.kind == "short" and a is not None:
            raw = post.get(f"points_{q.pk}", "")
            if raw.isdigit():
                a.points = min(int(raw), q.points)
                a.save(update_fields=["points"])
    mark(invite)


@require_POST
def test_delete(request, pk):
    test = get_object_or_404(Test, pk=pk)
    if not request.user.is_superuser and test.owner_id != request.user.pk:
        raise Http404()
    job_id = test.job_id
    test.delete()
    messages.success(request, "Test deleted.")
    return redirect("hiring:board", pk=job_id) if job_id else redirect("hiring:home")

