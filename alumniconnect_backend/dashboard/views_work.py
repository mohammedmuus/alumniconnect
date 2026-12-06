from django.contrib import messages
from django.db.models import Avg, Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from alumniconnect.branding import build_pdf, build_workbook, pdf_table, pdf_title, styles
from assessments.forms import TestForm
from assessments.models import Question, Test, TestInvite
from audit.utils import log
from hiring.screening import stars
from hiring.views import STAGES, _needs_scoring, applicants_report, rescore, run_action, save_marks
from jobs.models import APPLICATION_STATUS, Job
from mentorship.views import PROGRAMME_KINDS
from scheduling.forms import SessionForm, read_slots
from scheduling.models import KINDS, Session
from scheduling.services import cancel_session, save_session, session_rows

from .access import excel, paginate, pdf, staff_can

TABS = [("jobs", "CV screening"), ("sessions", "Interviews and programmes"), ("tests", "Tests")]


# ─────────────────────────────────────────────────────────────
# HIRING AND MENTORING
# Everything members plan for applicants and mentees: screening,
# interviews, programmes and tests. Staff see all of it, whoever made it,
# and use the same tools for jobs the team posts.
# ─────────────────────────────────────────────────────────────
@staff_can("content")
def work(request):
    tab = request.GET.get("tab", "jobs")
    tab = tab if tab in dict(TABS) else "jobs"
    q = request.GET.get("q", "").strip()[:80]
    kind = request.GET.get("kind", "")
    if tab == "jobs":
        qs = (Job.objects.exclude(status="removed").select_related("owner")
              .annotate(n=Count("applications", distinct=True), avg=Avg("applications__score"),
                        short=Count("applications", filter=Q(applications__status__in=["shortlisted", "interview", "offered", "hired"]), distinct=True)))
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(workplace__icontains=q) | Q(owner__first_name__icontains=q) | Q(owner__last_name__icontains=q))
        qs = qs.order_by("-created_at")
    elif tab == "sessions":
        qs = (Session.objects.select_related("owner", "job")
              .annotate(n=Count("invites", distinct=True), going=Count("invites", filter=Q(invites__status="accepted"), distinct=True)))
        if kind in dict(KINDS):
            qs = qs.filter(kind=kind)
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(owner__first_name__icontains=q) | Q(owner__last_name__icontains=q) | Q(job__title__icontains=q))
    else:
        qs = (Test.objects.select_related("owner", "job")
              .annotate(n=Count("invites", distinct=True), done=Count("invites", filter=Q(invites__status="submitted"), distinct=True)))
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(owner__first_name__icontains=q) | Q(owner__last_name__icontains=q) | Q(job__title__icontains=q))
    counts = {"jobs": Job.objects.exclude(status="removed").count(), "sessions": Session.objects.count(), "tests": Test.objects.count()}
    return render(request, "work.html", {"tab": tab, "tabs": [(k, label, counts[k]) for k, label in TABS], "page": paginate(request, qs, 25),
                                         "kinds": KINDS, "kind": kind, "now": timezone.now()})


# ─────────────────────────────────────────────────────────────
# CV SCREENING FOR ANY JOB
# ─────────────────────────────────────────────────────────────
@staff_can("content")
def work_job(request, pk):
    job = get_object_or_404(Job.objects.select_related("owner"), pk=pk)
    if request.method == "POST":
        if not request.user.can("content", "change"):
            return render(request, "denied.html", status=403)
        action = request.POST.get("action", "")
        if action == "rescore":
            rescore(job)
            messages.success(request, "Scores updated.")
        else:
            ids = [i for i in request.POST.getlist("ids") if i.isdigit()]
            apps = list(job.applications.filter(pk__in=ids).select_related("applicant"))
            if not apps:
                messages.error(request, "Choose at least one applicant.")
            else:
                ok, text = run_action(job, apps, action, request.POST, request.user)
                (messages.success if ok else messages.error)(request, text)
                if ok:
                    log(request, "changed", f"Applicants for {job}", text)
        return redirect(f"{reverse('dashboard:work_job', args=[pk])}?{request.GET.urlencode()}")
    export = request.GET.get("export")
    if export in ("pdf", "excel"):
        return applicants_report(job, export)
    if _needs_scoring(job):
        rescore(job)
    stage = request.GET.get("stage", "all")
    stage = stage if stage in dict(STAGES) else "all"
    qs = job.applications.select_related("applicant__profile").order_by("-score", "-created_at")
    if stage != "all":
        qs = qs.filter(status=stage)
    rows = list(qs)
    for a in rows:
        a.stars = stars(a.score)
    counts = dict(job.applications.values_list("status").annotate(n=Count("id")))
    stages = [(k, label, counts.get(k, 0) if k != "all" else sum(counts.values())) for k, label in STAGES]
    return render(request, "work_job.html", {"job": job, "rows": rows, "stage": stage, "stages": stages, "statuses": APPLICATION_STATUS,
                                             "sessions": job.sessions.filter(cancelled_at__isnull=True), "tests": job.tests.all()})


# ─────────────────────────────────────────────────────────────
# INTERVIEWS AND PROGRAMMES
# ─────────────────────────────────────────────────────────────
def _owner_for(job, user):
    """A session for a member's job belongs to that member, so replies reach them. Team jobs stay with staff."""
    return job.owner if job and job.owner_id and hasattr(job.owner, "profile") else user


@staff_can("content", "change")
def work_session_form(request, pk=None, job_pk=None):
    session = get_object_or_404(Session.objects.select_related("job"), pk=pk) if pk else None
    job = session.job if session else get_object_or_404(Job, pk=job_pk)
    if session and session.cancelled_at:
        raise Http404()
    interview = job is not None
    form = SessionForm(request.POST or None, instance=session, kinds=None if interview else PROGRAMME_KINDS)
    slot_error = ""
    if request.method == "POST":
        slots, slot_error = read_slots(request.POST)
        if form.is_valid() and not slot_error:
            owner = session.owner if session else _owner_for(job, request.user)
            obj = save_session(form, slots, owner, "interview" if interview else form.cleaned_data["kind"], job)
            log(request, "changed" if session else "created", f"{obj.get_kind_display()}: {obj}")
            messages.success(request, f"{obj.title} saved.")
            return redirect("dashboard:work_session", pk=obj.pk)
    rows = [(timezone.localtime(s.starts_at), timezone.localtime(s.ends_at), s.capacity) for s in session.slots.all()] if session else []
    back = reverse("dashboard:work_session", args=[session.pk]) if session else reverse("dashboard:work_job", args=[job.pk])
    return render(request, "work_session_form.html", {"form": form, "session": session, "job": job, "slot_rows": rows, "slot_error": slot_error, "back": back})


@staff_can("content")
def work_session(request, pk):
    session = get_object_or_404(Session.objects.select_related("owner", "job"), pk=pk)
    export = request.GET.get("export")
    if export in ("pdf", "excel"):
        headers, data = session_rows(session)
        title = f"{session.title} schedule"
        if export == "excel":
            return excel(build_workbook("Schedule", headers, data, notes=[session.title, session.get_kind_display(), f"Organiser: {session.owner}"]), f"{title}.xlsx")
        where = session.meeting_link if session.is_online else session.venue
        story = pdf_title(title, f"{session.get_kind_display()} by {session.owner}. {session.get_mode_display()}: {where}.") + [pdf_table([headers] + data, [130, 70, 150, 90, 100, 150], styles())]
        return pdf(build_pdf(title, story, wide=True), f"{title}.pdf")
    return render(request, "work_session.html", {"session": session, "invites": session.invites.select_related("user__profile", "slot"),
                                                 "slots": session.slots_with_counts()})


@staff_can("content", "change")
@require_POST
def work_session_cancel(request, pk):
    session = get_object_or_404(Session, pk=pk)
    if not session.cancelled_at:
        cancel_session(session, request.user)
        log(request, "changed", f"{session.get_kind_display()}: {session}", "Cancelled")
        messages.success(request, f"{session.title} is cancelled and everyone invited is told.")
    return redirect("dashboard:work_session", pk=pk)


@staff_can("content", "delete")
@require_POST
def work_session_delete(request, pk):
    session = get_object_or_404(Session, pk=pk)
    if not session.cancelled_at:
        cancel_session(session, request.user)
    name = f"{session.get_kind_display()}: {session}"
    session.delete()
    log(request, "deleted", name)
    messages.success(request, "Deleted.")
    return redirect(f"{reverse('dashboard:work')}?tab=sessions")


# ─────────────────────────────────────────────────────────────
# TESTS
# ─────────────────────────────────────────────────────────────
@staff_can("content", "change")
def work_test_form(request, pk=None, job_pk=None):
    test = get_object_or_404(Test.objects.select_related("job"), pk=pk) if pk else None
    job = test.job if test else get_object_or_404(Job, pk=job_pk)
    if test and test.invites.exclude(status="invited").exists():
        messages.error(request, "Someone has already started this test, so its questions can no longer change.")
        return redirect("dashboard:work_test", pk=test.pk)
    form = TestForm(request.POST or None, instance=test)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.job = job
        if not obj.owner_id:
            obj.owner = _owner_for(job, request.user)
        obj.save()
        obj.questions.all().delete()
        Question.objects.bulk_create([Question(test=obj, order=i, **q) for i, q in enumerate(form.cleaned_data["questions_json"])])
        log(request, "changed" if test else "created", f"Test: {obj}")
        messages.success(request, f"{obj.title} saved.")
        return redirect("dashboard:work_test", pk=obj.pk)
    existing = [{"text": q.text, "kind": q.kind, "choices": q.choices, "answer": q.answer, "points": q.points} for q in test.questions.all()] if test else []
    back = reverse("dashboard:work_test", args=[test.pk]) if test else reverse("dashboard:work_job", args=[job.pk])
    return render(request, "work_test_form.html", {"form": form, "test": test, "job": job, "existing": existing, "back": back})


@staff_can("content")
def work_test(request, pk):
    test = get_object_or_404(Test.objects.select_related("owner", "job"), pk=pk)
    invites = sorted(test.invites.select_related("user__profile"), key=lambda i: (i.score is None, -(i.score or 0)))
    export = request.GET.get("export")
    if export in ("pdf", "excel"):
        headers = ["Rank", "Name", "Member ID", "Status", "Score", "Out of", "Sent in"]
        data = [[n, i.user.get_full_name(), i.user.profile.member_id or "", i.get_status_display() + (" (marking)" if i.needs_marking else ""),
                 i.score if i.score is not None else "", test.max_score, timezone.localtime(i.submitted_at).strftime("%d %b %Y %H:%M") if i.submitted_at else ""]
                for n, i in enumerate(invites, 1)]
        title = f"{test.title} results"
        if export == "excel":
            return excel(build_workbook("Results", headers, data, notes=[test.title, test.job.title if test.job else ""]), f"{title}.xlsx")
        story = pdf_title(title, f"{test.job.title if test.job else ''}. {len(invites)} invited. Marked out of {test.max_score}.")
        story.append(pdf_table([headers] + [[str(v) for v in r] for r in data], [36, 160, 80, 120, 50, 50, 110], styles()))
        return pdf(build_pdf(title, story), f"{title}.pdf")
    return render(request, "work_test.html", {"test": test, "invites": invites, "questions": test.questions.all(),
                                              "locked": test.invites.exclude(status="invited").exists()})


@staff_can("content", "change")
def work_marking(request, pk):
    invite = get_object_or_404(TestInvite.objects.select_related("test", "user"), pk=pk)
    answers = {a.question_id: a for a in invite.answers.all()}
    items = [(q, answers.get(q.pk)) for q in invite.test.questions.all()]
    if request.method == "POST":
        save_marks(invite, items, request.POST)
        log(request, "changed", f"Test: {invite.test}", f"Marked {invite.user}")
        messages.success(request, "Marks saved.")
        return redirect("dashboard:work_test", pk=invite.test_id)
    return render(request, "work_marking.html", {"invite": invite, "items": items})


@staff_can("content", "delete")
@require_POST
def work_test_delete(request, pk):
    test = get_object_or_404(Test, pk=pk)
    name = test.title
    test.delete()
    log(request, "deleted", f"Test: {name}")
    messages.success(request, f"{name} deleted.")
    return redirect(f"{reverse('dashboard:work')}?tab=tests")
