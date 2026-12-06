from django.conf import settings
from django.db import models

MODES = [("online", "Online"), ("in_person", "In person"), ("both", "Online or in person")]


class MentorOffer(models.Model):
    """A member's offer to mentor students and younger graduates."""

    mentor = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mentor_offer")
    topics = models.CharField(max_length=200, help_text="Separate topics with commas, for example Medicine, Study abroad")
    about = models.TextField(max_length=600, help_text="What you can help with")
    mode = models.CharField(max_length=10, choices=MODES, default="online")
    available = models.CharField(max_length=60, blank=True, verbose_name="When you are free", help_text="For example Tue, 7 PM")
    places = models.PositiveSmallIntegerField(default=2, help_text="Mentees you can take each month")
    is_open = models.BooleanField(default=True, verbose_name="Taking new mentees")
    show_on_website = models.BooleanField(default=False, help_text="Staff choose which mentors appear on the home page")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return str(self.mentor)

    @property
    def topic_list(self):
        return [t.strip() for t in self.topics.split(",") if t.strip()]

    @classmethod
    def for_website(cls):
        return cls.objects.filter(show_on_website=True, is_open=True, mentor__is_active=True).select_related("mentor__profile__olevel_school", "mentor__profile__alevel_school")


REQUEST_STATUS = [("pending", "Waiting"), ("accepted", "Accepted"), ("declined", "Declined"), ("cancelled", "Cancelled")]


class MentorRequest(models.Model):
    """A member asking a mentor for help. Accepting opens a conversation in messages."""

    mentor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mentoring_requests")
    mentee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mentoring_asked")
    topic = models.CharField(max_length=60, blank=True)
    message = models.TextField(max_length=800)
    status = models.CharField(max_length=10, choices=REQUEST_STATUS, default="pending")
    from_mentor = models.BooleanField(default=False, help_text="The mentor asked to add this member as a mentee")
    reply = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["mentor", "status"])]

    def __str__(self):
        return f"{self.mentee} to {self.mentor}"


def other_side(req, user):
    """The person on the other side of a request from this member's view."""
    return req.mentee if req.mentor_id == user.pk else req.mentor
