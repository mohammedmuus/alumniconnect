import uuid

from django.conf import settings
from django.db import models

PLATFORMS = [("android", "Android"), ("ios", "iOS")]


class AppSession(models.Model):
    """
    One signed in app install. The app holds a short access token and a
    refresh token that changes every time it is used. A refresh token used
    twice means it was copied, so the whole session ends.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="app_sessions")
    refresh_hash = models.CharField(max_length=64, unique=True)
    previous_hash = models.CharField(max_length=64, blank=True, db_index=True)
    password_mark = models.CharField(max_length=32, help_text="Changes when the password changes, which ends the session")
    platform = models.CharField(max_length=10, choices=PLATFORMS, blank=True)
    device_name = models.CharField(max_length=80, blank=True)
    app_version = models.CharField(max_length=20, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    ended_reason = models.CharField(max_length=40, blank=True)
    pulse_hash = models.CharField(max_length=64, blank=True, db_index=True,
                                  help_text="Lets the phone check for new messages in the background without its sign in tokens")

    class Meta:
        ordering = ["-last_seen"]
        indexes = [models.Index(fields=["user", "ended_at"])]

    def __str__(self):
        return f"{self.user} on {self.device_name or self.platform or 'an app'}"


class DownloadTicket(models.Model):
    """A five minute, single use link the app opens in the browser to fetch a branded PDF or Excel file."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    path = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
