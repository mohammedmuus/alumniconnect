import os
from urllib.parse import quote

from django import forms
from django.contrib import messages
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from django.core.validators import FileExtensionValidator
from django.db.models import Count, Exists, OuterRef, Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from alumniconnect.ratelimit import over_limit
from alumniconnect.validators import max_5mb
from dashboard.forms import JobForm
from feed.services import share_job
from hiring.screening import is_docx, read_text
from jobs.models import APPLICATION_STATUS, JOB_KINDS, Job, JobApplication, SavedJob
from messaging.models import can_message
from messaging.services import send_note
from notifications.models import notify
from tastes import services as tastes

from .views import can_post_jobs

FILTERS = ([("all", "All")] + [(k, label) for k, label in JOB_KINDS if k in ("full_time", "part_time", "internship", "contract")]
           + [("saved", "Saved"), ("applied", "Applied"), ("mine", "My posts")])


def filtered_jobs(user, f):
    """The jobs behind one filter: open jobs by kind, saved, the ones you applied to (open or closed) or your own posts."""
    if f == "mine":
        return Job.objects.filter(owner=user).exclude(status="removed")
    if f == "saved":
        return _open_jobs().filter(saves__user=user)
    if f == "applied":
        return Job.objects.filter(applications__applicant=user).exclude(status="removed")
    return _open_jobs() if f == "all" else _open_jobs().filter(kind=f)


def viewable_jobs(user):
    """Open jobs, your own and the ones you applied to."""
    return Job.objects.filter(Q(pk__in=_open_jobs().values("pk")) | Q(owner=user) | Q(applications__applicant=user)).exclude(status="removed").distinct()


def _open_jobs():
    today = timezone.localdate()
    return Job.objects.filter(status="open").filter(Q(closes_on__isnull=True) | Q(closes_on__gte=today))


def _annotated(qs, user):
    return (qs.select_related("owner__profile")
            .annotate(applicants=Count("applications", distinct=True),
                      saved=Exists(SavedJob.objects.filter(job=OuterRef("pk"), user=user))))


def jobs(request, pk=None):
    user = request.user
    f = request.GET.get("f", "all")
    f = f if f in dict(FILTERS) else "all"
    q = request.GET.get("q", "").strip()[:80]
    qs = filtered_jobs(user, f)
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(workplace__icontains=q) | Q(location__icontains=q))
    page = Paginator(_annotated(qs, user).order_by("-created_at", "-pk"), 20).get_page(request.GET.get("page"))
    items = list(page.object_list)
    selected = None
    if pk:
        selected = get_object_or_404(_annotated(viewable_jobs(user), user), pk=pk)
    elif items:
        selected = items[0]
    applied = JobApplication.objects.filter(job=selected, applicant=user).first() if selected else None
    can_msg_owner = bool(selected and selected.owner and selected.owner != user and can_message(user, selected.owner))
    context = {"items": items, "f": f, "q": q, "filters": FILTERS, "selected": selected, "applied": applied, "detail": bool(pk),
               "can_post": can_post_jobs(user), "can_msg_owner": can_msg_owner, "nav_key": "jobs",
               "page": page, "keep": "&".join(x for x in [f"f={f}" if f != "all" else "", f"q={quote(q)}" if q else ""] if x)}
    return render(request, "portal_jobs.html", context)


# ─────────────────────────────────────────────────────────────
# SAVING AND APPLYING
# ─────────────────────────────────────────────────────────────
@require_POST
def job_save(request, pk):
    job = get_object_or_404(_open_jobs(), pk=pk)
    obj, created = SavedJob.objects.get_or_create(job=job, user=request.user)
    if not created:
        obj.delete()
    text = "Job saved." if created else "Removed from saved jobs."
    if request.headers.get("X-Requested-With") == "fetch":
        return JsonResponse({"ok": True, "on": created, "message": text})
    messages.success(request, text)
    return redirect("portal:job", pk=pk)


class ApplyForm(forms.Form):
    note = forms.CharField(max_length=800, required=False, widget=forms.Textarea(attrs={"rows": 4}))
    cv = forms.FileField(required=False, validators=[max_5mb, FileExtensionValidator(["pdf", "docx"])], label="CV as a PDF or Word file")

    def clean_cv(self):
        cv = self.cleaned_data.get("cv")
        if cv:
            data = cv.read()
            cv.seek(0)
            if cv.name.lower().endswith(".pdf") and not data.startswith(b"%PDF-"):
                raise forms.ValidationError("Choose a PDF or Word file.")
            if cv.name.lower().endswith(".docx") and not is_docx(data):
                raise forms.ValidationError("Choose a PDF or Word file.")
        return cv


def keep_cv(profile, upload):
    """Keeps an uploaded CV on the profile for one tap applications, replacing the one before."""
    upload.seek(0)
    content = upload.read()
    upload.seek(0)
    old = profile.cv.name if profile.cv else ""
    profile.cv.save(upload.name, ContentFile(content), save=False)
    profile.cv_name = os.path.basename(upload.name)[:120]
    profile.save(update_fields=["cv", "cv_name"])
    if old and old != profile.cv.name:
        profile.cv.storage.delete(old)


def forget_cv(profile):
    if profile.cv:
        profile.cv.delete(save=False)
    profile.cv_name = ""
    profile.save(update_fields=["cv", "cv_name"])


def apply_to_job(user, job, data, files):
    """Sends an application with an optional CV. Returns (ok, message). Used by the portal and the apps.
    With use_saved the CV kept on the profile goes with it; with keep_cv a new CV is also kept for next time."""
    if job.owner_id == user.pk:
        return False, "This is your own job."
    if JobApplication.objects.filter(job=job, applicant=user).exists():
        return True, "You have already applied."
    if over_limit(f"apply:{user.pk}", 20, 86400):
        return False, "You have applied to many jobs today. Please try again tomorrow."
    form = ApplyForm(data, files)
    if not form.is_valid():
        return False, " ".join(e for errs in form.errors.values() for e in errs)
    application = JobApplication(job=job, applicant=user, note=form.cleaned_data["note"])
    upload = form.cleaned_data.get("cv")
    profile = user.profile
    if upload:
        if str(data.get("keep_cv", "")).lower() in ("1", "true", "on"):
            keep_cv(profile, upload)
        application.cv = upload
        application.cv_text = read_text(upload, upload.name)
        upload.seek(0)
    elif str(data.get("use_saved", "")).lower() in ("1", "true", "on") and profile.cv:
        with profile.cv.open("rb") as fh:
            content = fh.read()
        name = profile.cv_name or os.path.basename(profile.cv.name)
        application.cv.save(name, ContentFile(content), save=False)
        application.cv_text = read_text(ContentFile(content, name=name), name)
    application.save()
    if job.owner:
        send_note(user, job.owner, f"I applied for {job.title} at {job.workplace}." + (f"\n\n{application.note}" if application.note else ""))
        notify(job.owner, "job", f"{user} applied for {job.title}.", reverse("portal:job_applicants", args=[job.pk]), actor=user,
               email_subject=f"New application for {job.title}", button="See applicants",
               email_lines=[f"{user} applied for {job.title} through Alumni Connect."])
    tastes.learn(user, tastes.topics_of(f"{job.title} {job.description}"), "apply")
    return True, "Your application is sent."


@require_POST
def job_apply(request, pk):
    job = get_object_or_404(_open_jobs().select_related("owner"), pk=pk)
    if job.owner_id == request.user.pk:
        raise Http404()
    done, message = apply_to_job(request.user, job, request.POST, request.FILES)
    (messages.success if done else messages.error)(request, message)
    return redirect("portal:job", pk=pk)


def withdraw_application(application):
    if application.cv:
        application.cv.delete(save=False)
    application.delete()


@require_POST
def cv_forget(request):
    forget_cv(request.user.profile)
    messages.success(request, "Your saved CV is removed.")
    to = request.POST.get("next", "")
    return redirect(to if to.startswith("/portal/") and "//" not in to else reverse("portal:jobs"))


@require_POST
def job_withdraw(request, pk):
    withdraw_application(get_object_or_404(JobApplication, job_id=pk, applicant=request.user))
    messages.success(request, "Your application is withdrawn.")
    return redirect("portal:job", pk=pk)


# ─────────────────────────────────────────────────────────────
# POSTING
# Only members who turned on job posting, and super admins, post jobs.
# ─────────────────────────────────────────────────────────────
class MemberJobForm(JobForm):
    class Meta(JobForm.Meta):
        fields = ["title", "workplace", "location", "kind", "work_mode", "closes_on", "apply_link", "logo", "description"]
        labels = {"apply_link": "Also apply by link or email", "description": "About the role", "logo": "Workplace logo"}
        help_texts = {"apply_link": "Optional. Members can always apply here with their profile."}

    def clean_closes_on(self):
        day = self.cleaned_data.get("closes_on")
        if day and day < timezone.localdate():
            raise forms.ValidationError("Choose a date from today on.")
        return day


def save_member_job(user, form, job):
    if not job and over_limit(f"job:{user.pk}", 10, 86400):
        return None, "You have posted many jobs today. Please try again tomorrow."
    obj = form.save(commit=False)
    if not job:
        obj.owner, obj.status = user, "open"
    obj.save()
    share_job(obj)
    return obj, "Your job is posted." if not job else "Job saved."


def delete_job(job, by):
    """Applicants still waiting are told, and their CVs go with the job."""
    for application in job.applications.select_related("applicant"):
        if application.status not in ("hired", "not_selected"):
            notify(application.applicant, "job", f"{job.title} at {job.workplace} is no longer open.", reverse("portal:jobs"), actor=by)
        if application.cv:
            application.cv.delete(save=False)
    job.delete()


def job_form(request, pk=None):
    user = request.user
    if not can_post_jobs(user):
        return render(request, "portal_switch.html", {"nav_key": "jobs", "what": "jobs", "title": "Post a job",
                                                      "text": "Turn on job posting in your settings to share jobs with members."})
    job = get_object_or_404(Job.objects.exclude(status="removed"), pk=pk, owner=user) if pk else None
    form = MemberJobForm(request.POST or None, request.FILES or None, instance=job)
    if request.method == "POST" and form.is_valid():
        obj, message = save_member_job(user, form, job)
        if obj is None:
            messages.error(request, message)
            return redirect("portal:jobs")
        messages.success(request, message)
        return redirect("portal:job", pk=obj.pk)
    return render(request, "portal_job_form.html", {"form": form, "job": job, "nav_key": "jobs"})


@require_POST
def job_toggle(request, pk):
    job = get_object_or_404(Job.objects.exclude(status="removed"), pk=pk, owner=request.user)
    job.status = "closed" if job.status == "open" else "open"
    job.save(update_fields=["status", "updated_at"])
    messages.success(request, "Job closed." if job.status == "closed" else "Job open again.")
    return redirect("portal:job", pk=pk)


@require_POST
def job_delete(request, pk):
    """The poster deletes their job. Applicants are told and their CVs are removed with it."""
    job = get_object_or_404(Job, pk=pk, owner=request.user)
    title = job.title
    delete_job(job, request.user)
    messages.success(request, f"{title} deleted.")
    return redirect(f"{reverse('portal:jobs')}?f=mine")


def applicants(request, pk):
    job = get_object_or_404(Job, pk=pk, owner=request.user)
    if request.method == "POST":
        application = get_object_or_404(JobApplication, pk=request.POST.get("app"), job=job)
        status = request.POST.get("status")
        if status in dict(APPLICATION_STATUS) and status != application.status:
            application.status = status
            application.save(update_fields=["status"])
            label = dict(APPLICATION_STATUS)[status].lower()
            notify(application.applicant, "job", f"Your application for {job.title} is {label}.", reverse("portal:job", args=[job.pk]), actor=request.user,
                   email_subject=f"Update on {job.title}", email_lines=[f"Your application for {job.title} at {job.workplace} is {label}."])
            messages.success(request, "Applicant updated.")
        return redirect("portal:job_applicants", pk=pk)
    rows = job.applications.select_related("applicant__profile__olevel_school", "applicant__profile__alevel_school")
    return render(request, "portal_applicants.html", {"job": job, "rows": rows, "statuses": APPLICATION_STATUS, "nav_key": "jobs"})


@require_GET
def cv_file(request, pk):
    application = get_object_or_404(JobApplication.objects.select_related("job", "applicant"), pk=pk)
    allowed = (application.applicant_id, application.job.owner_id)
    if (request.user.pk not in allowed and not request.user.is_superuser) or not application.cv:
        raise Http404()
    return cv_response(application)


def cv_response(application):
    """The CV as a download named after the applicant, as PDF or Word."""
    try:
        handle = open(application.cv.path, "rb")
    except (FileNotFoundError, NotImplementedError):
        raise Http404()
    docx = application.cv_is_docx
    kind = "application/vnd.openxmlformats-officedocument.wordprocessingml.document" if docx else "application/pdf"
    name = "".join(ch for ch in application.applicant.get_full_name() if ch.isalnum() or ch == " ").strip() or "Applicant"
    response = FileResponse(handle, as_attachment=True, filename=f"{name} CV.{'docx' if docx else 'pdf'}", content_type=kind)
    response["Content-Length"] = str(os.path.getsize(application.cv.path))
    return response
