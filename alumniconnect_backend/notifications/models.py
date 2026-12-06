import logging

from django.conf import settings
from django.db import models

from emails.utils import send_branded

from .prefs import wants

log = logging.getLogger(__name__)

KINDS = [("connection", "Connections"), ("post", "Posts"), ("event", "Events"), ("job", "Jobs"), ("mentoring", "Mentoring"), ("message", "Messages"), ("giving", "Giving"), ("approval", "Approvals"), ("system", "Alumni Connect")]


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=12, choices=KINDS, default="system")
    text = models.CharField(max_length=240)
    link = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "read_at"]), models.Index(fields=["user", "-created_at"])]

    def __str__(self):
        return self.text


def notify(user, kind, text, link="", actor=None, email_subject="", email_lines=None, button="Open Alumni Connect"):
    """
    Adds a note to the member's bell and, when a subject is given and the
    member keeps email alerts on, sends the same note as a branded email.
    """
    if user is None or not user.is_active or (actor is not None and actor.pk == user.pk):
        return None
    note = Notification.objects.create(user=user, kind=kind, text=text[:240], link=link[:240], actor=actor)
    profile = getattr(user, "profile", None)
    if email_subject and user.email and wants(profile, kind, "email"):
        try:
            send_branded(user.email, email_subject, "member_note", {
                "name": user.first_name, "lines": email_lines or [text], "button": button,
                "link": settings.SITE_URL + link if link.startswith("/") else link,
            })
        except Exception:
            log.exception("Could not email a notification to member %s", user.pk)
    if wants(profile, kind, "push"):
        from .push import push_note

        push_note(note)
    return note


class PushDevice(models.Model):
    """A phone that gets push notifications through Firebase. Removed when the phone signs out or the token stops working."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="push_devices")
    token = models.CharField(max_length=300, unique=True)
    platform = models.CharField(max_length=10, choices=[("android", "Android"), ("ios", "iPhone")])
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["user"])]
