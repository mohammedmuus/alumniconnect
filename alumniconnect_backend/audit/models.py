from django.conf import settings
from django.db import models

ACTION_KINDS = [
    ("signed_in", "Signed in"),
    ("signed_out", "Signed out"),
    ("failed_sign_in", "Failed sign in"),
    ("created", "Created"),
    ("changed", "Changed"),
    ("deleted", "Deleted"),
    ("exported", "Exported"),
    ("sent", "Sent"),
    ("backup", "Backup"),
    ("payment", "Payment"),
]


class AuditLog(models.Model):
    """Append only record of every staff and system action."""

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    actor_label = models.CharField(max_length=120)
    action = models.CharField(max_length=20, choices=ACTION_KINDS)
    record = models.CharField(max_length=200)
    change = models.CharField(max_length=400, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    device = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["actor", "created_at"])]

    def __str__(self):
        return f"{self.actor_label} {self.action} {self.record}"


class BlockedAddress(models.Model):
    ip = models.GenericIPAddressField(unique=True)
    reason = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "blocked addresses"

    def __str__(self):
        return self.ip


class StaffSession(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="staff_sessions")
    session_key = models.CharField(max_length=64, unique=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    device = models.CharField(max_length=120, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-last_seen"]


class StaffDevice(models.Model):
    """Browsers a staff member has signed in from, so a new one can raise an alert email."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="staff_devices")
    token_hash = models.CharField(max_length=64, db_index=True)
    label = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # One phone or browser can be used by more than one account, so the
        # same device is remembered once per account.
        constraints = [models.UniqueConstraint(fields=["user", "token_hash"], name="one_device_per_account")]
