from django.conf import settings
from django.db import models
from django.db.models import Count, Q

KINDS = [("interview", "Interview"), ("programme", "Programme"), ("webinar", "Webinar"), ("training", "Training"), ("session", "Session")]
MODES = [("online", "Online"), ("physical", "In person")]
INVITE_STATUS = [("invited", "Waiting for a reply"), ("accepted", "Accepted"), ("declined", "Declined"), ("cancelled", "Cancelled")]


# ─────────────────────────────────────────────────────────────
# SESSIONS
# One meeting plan with one or more time slots: a job interview, a
# mentoring programme, a webinar or a training. Online sessions carry a
# meeting link; in person ones a venue and a map link.
# ─────────────────────────────────────────────────────────────
class Session(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sessions_owned")
    kind = models.CharField(max_length=12, choices=KINDS, default="interview")
    title = models.CharField(max_length=160)
    mode = models.CharField(max_length=10, choices=MODES, default="online")
    meeting_link = models.URLField(max_length=400, blank=True, help_text="Google Meet, Zoom, Teams or any meeting link")
    venue = models.CharField(max_length=200, blank=True)
    map_url = models.URLField(max_length=400, blank=True, verbose_name="Map link", help_text="Paste the Google Maps link of the place")
    notes = models.TextField(max_length=1500, blank=True, verbose_name="What to bring or prepare")
    job = models.ForeignKey("jobs.Job", null=True, blank=True, on_delete=models.CASCADE, related_name="sessions")
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @property
    def is_online(self):
        return self.mode == "online"

    def slots_with_counts(self):
        return self.slots.annotate(taken_n=Count("invites", filter=Q(invites__status="accepted"))).order_by("starts_at")


class Slot(models.Model):
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="slots")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    capacity = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["starts_at"]

    def __str__(self):
        return f"{self.session}: {self.starts_at:%d %b %H:%M}"

    @property
    def taken(self):
        return self.invites.filter(status="accepted").count()

    @property
    def is_full(self):
        return self.taken >= self.capacity


class Invite(models.Model):
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="invites")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="session_invites")
    slot = models.ForeignKey(Slot, null=True, blank=True, on_delete=models.SET_NULL, related_name="invites")
    status = models.CharField(max_length=10, choices=INVITE_STATUS, default="invited")
    message = models.TextField(max_length=800, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["session", "user"], name="one_invite_per_session")]

    def __str__(self):
        return f"{self.user} to {self.session}"
