import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, RegexValidator
from django.db import models, transaction

from alumniconnect.storage import private_storage
from alumniconnect.validators import max_5mb

SOURCES = [("web", "Web"), ("android", "Android app"), ("ios", "iOS app"), ("staff", "Added by staff")]


def saved_cv_path(instance, filename):
    ext = "docx" if filename.lower().endswith(".docx") else "pdf"
    return f"cvs/members/{uuid.uuid4()}.{ext}"


class School(models.Model):
    """Schools members can pick at sign up. The code builds the member ID, for example 2015FB-001."""

    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(
        max_length=6, unique=True,
        validators=[RegexValidator(r"^[A-Z]{2,6}$", "Use 2 to 6 capital letters, for example FB.")],
    )
    logo = models.ImageField(
        upload_to="schools/", blank=True,
        validators=[max_5mb, FileExtensionValidator(["png"])],
        help_text="PNG with a clear or white background. Used on member ID cards.",
    )
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class IdCounter(models.Model):
    """Last number given out for one school and graduation year."""

    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="+")
    year = models.PositiveSmallIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["school", "year"], name="unique_id_counter")]


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    member_id = models.CharField(max_length=20, unique=True, null=True, blank=True, editable=False, help_text="Given when the email is confirmed")
    last_active_at = models.DateTimeField(null=True, blank=True, editable=False)
    show_last_seen = models.BooleanField(default=True, verbose_name="Show when I was last online",
                                         help_text="When off, others do not see when you were online and you do not see theirs")
    # A CV kept for one tap applications. Private, only sent with an application the member makes.
    cv = models.FileField(upload_to=saved_cv_path, storage=private_storage, blank=True, max_length=200,
                          validators=[max_5mb, FileExtensionValidator(["pdf", "docx"])])
    cv_name = models.CharField(max_length=120, blank=True)
    olevel_school = models.ForeignKey(School, null=True, blank=True, on_delete=models.PROTECT, related_name="olevel_members", verbose_name="Form 4 / Year 10 school")
    olevel_year = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="Form 4 / Year 10, year finished")
    alevel_school = models.ForeignKey(School, null=True, blank=True, on_delete=models.PROTECT, related_name="alevel_members", verbose_name="A-level / Year 12-13 school")
    alevel_year = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="A-level / Year 12-13, year finished")
    headline = models.CharField(max_length=120, blank=True, help_text="For example Civil engineer")
    field = models.ForeignKey("content.Topic", null=True, blank=True, on_delete=models.SET_NULL, related_name="+", limit_choices_to={"kind": "field"}, verbose_name="Field of work")
    workplace = models.CharField(max_length=120, blank=True)
    city = models.CharField(max_length=80, blank=True)
    country = models.CharField(max_length=80, blank=True, default="Tanzania")
    photo = models.ImageField(upload_to="profiles/", blank=True, validators=[max_5mb, FileExtensionValidator(["jpg", "jpeg", "png", "webp"])])
    cover = models.ImageField(upload_to="profiles/covers/", blank=True, validators=[max_5mb, FileExtensionValidator(["jpg", "jpeg", "png", "webp"])],
                              verbose_name="Cover photo", help_text="The wide picture at the top of your profile")
    bio = models.TextField(max_length=600, blank=True, verbose_name="About")
    private_profile = models.BooleanField(default=False, verbose_name="Keep my profile private",
                                          help_text="Only your connections see your about and details. Everyone still sees posts you share with them.")
    show_email = models.BooleanField(default=False, verbose_name="Show my email to members")
    show_phone = models.BooleanField(default=False, verbose_name="Show my phone to members")
    show_workplace = models.BooleanField(default=True, verbose_name="Show my workplace to members")
    show_in_search = models.BooleanField(default=True, verbose_name="Show me in the member directory")
    email_notes = models.BooleanField(default=True, verbose_name="Email me about invitations, messages and events")
    note_prefs = models.JSONField(default=dict, blank=True, verbose_name="Notification settings per type")
    tours = models.JSONField(default=dict, blank=True, editable=False, help_text="Which tours the member has closed")
    posts_jobs = models.BooleanField(default=False, verbose_name="Posts jobs")
    mentors = models.BooleanField(default=False, verbose_name="Offers mentoring")
    # ─────────────────────────────────────────────────────────────
    # MEMBERSHIP APPROVAL
    # New members can only look around and like posts until a class
    # representative of their batch or an alumni admin approves them.
    # ─────────────────────────────────────────────────────────────
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    rep_olevel = models.BooleanField(default=False, verbose_name="Class representative, Form 4 / Year 10 batch")
    rep_alevel = models.BooleanField(default=False, verbose_name="Class representative, A-level / Year 12-13 batch")
    reps_asked_at = models.DateTimeField(null=True, blank=True, editable=False)
    source = models.CharField(max_length=10, choices=SOURCES, default="web")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["olevel_school", "olevel_year"]), models.Index(fields=["alevel_school", "alevel_year"])]

    def __str__(self):
        return f"{self.user} ({self.member_id or 'not confirmed'})"

    @property
    def approved(self):
        return self.approved_at is not None or self.user.is_staff

    @property
    def is_rep(self):
        return (self.rep_olevel and bool(self.olevel_year)) or (self.rep_alevel and bool(self.alevel_year))

    # ─────────────────────────────────────────────────────────────
    # MEMBER ID
    # Taken from the Form 4 school and year. Form 6 is used only when
    # the member did not do Form 4 at one of our schools.
    # ─────────────────────────────────────────────────────────────
    @property
    def id_school(self):
        return self.olevel_school if self.olevel_year else self.alevel_school

    @property
    def id_year(self):
        return self.olevel_year or self.alevel_year

    @property
    def classes(self):
        """The school and year pairs this member finished, used to find classmates."""
        return [(s, y) for s, y in ((self.olevel_school_id, self.olevel_year), (self.alevel_school_id, self.alevel_year)) if s and y]

    @property
    def class_label(self):
        if self.id_school and self.id_year:
            return f"{self.id_school.name}, {self.id_year}"
        return ""

    def clean(self):
        if bool(self.olevel_school) != bool(self.olevel_year):
            raise ValidationError("Choose both the Form 4 / Year 10 school and year, or N/A for both.")
        if bool(self.alevel_school) != bool(self.alevel_year):
            raise ValidationError("Choose both the A-level / Year 12-13 school and year, or N/A for both.")
        if not self.olevel_year and not self.alevel_year:
            raise ValidationError("Add a Form 4 / Year 10 or an A-level / Year 12-13 school and year.")

    def save(self, *args, **kwargs):
        if not self.member_id and self.user.is_active:
            school, year = self.id_school, self.id_year
            if not school or not year:
                raise ValidationError("A school and graduation year are needed to give a member ID.")
            with transaction.atomic():
                counter, _ = IdCounter.objects.select_for_update().get_or_create(school=school, year=year)
                counter.last += 1
                counter.save(update_fields=["last"])
                self.member_id = f"{year}{school.code}-{counter.last:03d}"
                super().save(*args, **kwargs)
                if self.approved_at is None:
                    # A new member: their class representatives are asked once it is saved.
                    from .approval import announce

                    transaction.on_commit(lambda: announce(self))
            return
        super().save(*args, **kwargs)
