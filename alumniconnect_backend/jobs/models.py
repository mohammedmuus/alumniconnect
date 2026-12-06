from django.conf import settings
from django.core.validators import FileExtensionValidator
import uuid

from django.db import models
from django.utils import timezone

from alumniconnect.storage import private_storage
from alumniconnect.validators import max_5mb

JOB_KINDS = [("full_time", "Full time"), ("part_time", "Part time"), ("internship", "Internship"), ("contract", "Contract"), ("volunteer", "Volunteer")]
WORK_MODES = [("on_site", "On site"), ("remote", "Remote"), ("hybrid", "Hybrid")]
JOB_STATUS = [("open", "Open"), ("closed", "Closed"), ("removed", "Removed by staff")]


class Job(models.Model):
    """A job posted by a member who has job posting on, or by staff."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="jobs")
    title = models.CharField(max_length=120)
    workplace = models.CharField(max_length=120)
    logo = models.ImageField(upload_to="jobs/", blank=True, validators=[max_5mb, FileExtensionValidator(["png", "jpg", "jpeg", "webp"])], help_text="Workplace logo")
    location = models.CharField(max_length=80, help_text="For example Dar es Salaam")
    kind = models.CharField(max_length=12, choices=JOB_KINDS, default="full_time")
    work_mode = models.CharField(max_length=10, choices=WORK_MODES, default="on_site")
    description = models.TextField()
    apply_link = models.CharField(max_length=200, blank=True, help_text="A web link or an email address for applications")
    closes_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=JOB_STATUS, default="open")
    show_on_website = models.BooleanField(default=False, help_text="Staff choose which jobs appear on the home page")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "closes_on"]), models.Index(fields=["show_on_website", "status"])]

    def __str__(self):
        return f"{self.title}, {self.workplace}"

    @property
    def is_open(self):
        return self.status == "open" and (self.closes_on is None or self.closes_on >= timezone.localdate())

    @classmethod
    def for_website(cls):
        today = timezone.localdate()
        return cls.objects.filter(show_on_website=True, status="open").filter(models.Q(closes_on__isnull=True) | models.Q(closes_on__gte=today))


APPLICATION_STATUS = [("received", "Received"), ("shortlisted", "Shortlisted"), ("interview", "Interview"), ("offered", "Offered"),
                      ("hired", "Hired"), ("not_selected", "Not selected")]


def cv_path(instance, filename):
    ext = "docx" if filename.lower().endswith(".docx") else "pdf"
    return f"cvs/{instance.job_id}/{uuid.uuid4()}.{ext}"


class JobApplication(models.Model):
    """A member applying with their profile, an optional CV and a short note."""

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="applications")
    applicant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="job_applications")
    note = models.TextField(max_length=800, blank=True)
    cv = models.FileField(upload_to=cv_path, storage=private_storage, blank=True, max_length=200,
                          validators=[max_5mb, FileExtensionValidator(["pdf", "docx"])])
    status = models.CharField(max_length=12, choices=APPLICATION_STATUS, default="received")
    created_at = models.DateTimeField(auto_now_add=True)
    # CV screening: the text read from the CV and the match score against the job.
    cv_text = models.TextField(blank=True)
    score = models.PositiveSmallIntegerField(null=True, blank=True)
    score_detail = models.JSONField(default=dict, blank=True)
    scored_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["job", "applicant"], name="one_application_per_job")]

    def __str__(self):
        return f"{self.applicant} for {self.job}"

    @property
    def cv_is_docx(self):
        return bool(self.cv) and self.cv.name.lower().endswith(".docx")


class SavedJob(models.Model):
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="saves")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_jobs")
    created_at = models.DateTimeField(auto_now_add=True)
    folder = models.ForeignKey("feed.SaveFolder", on_delete=models.SET_NULL, null=True, blank=True, related_name="jobs")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["job", "user"], name="one_job_save_per_member")]
