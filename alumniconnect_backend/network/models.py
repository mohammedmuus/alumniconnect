from django.conf import settings
from django.db import models
from django.db.models import F, Q

STATUSES = [("pending", "Waiting"), ("accepted", "Connected"), ("ignored", "Ignored")]


# ─────────────────────────────────────────────────────────────
# CONNECTIONS
# One row per pair. An ignored invitation still reads as waiting
# for the member who sent it; the other member can connect later
# and that accepts it.
# ─────────────────────────────────────────────────────────────
class Connection(models.Model):
    from_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_connections")
    to_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="received_connections")
    status = models.CharField(max_length=10, choices=STATUSES, default="pending")
    asked_profile = models.BooleanField(default=False, help_text="Sent from a private profile to ask to see it")
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["from_user", "to_user"], name="one_connection_per_pair"),
            models.CheckConstraint(condition=~Q(from_user=F("to_user")), name="no_self_connection"),
        ]
        indexes = [models.Index(fields=["to_user", "status"]), models.Index(fields=["from_user", "status"])]

    def __str__(self):
        return f"{self.from_user} to {self.to_user} ({self.status})"

    @classmethod
    def between(cls, a, b):
        return cls.objects.filter(Q(from_user=a, to_user=b) | Q(from_user=b, to_user=a)).first()

    @classmethod
    def connected_ids(cls, user):
        rows = cls.objects.filter(Q(from_user=user) | Q(to_user=user), status="accepted").values_list("from_user_id", "to_user_id")
        return {b if a == user.pk else a for a, b in rows}

    @classmethod
    def states(cls, user, ids):
        """Maps each user id to connected, sent or received for the buttons on cards."""
        result = {}
        rows = cls.objects.filter(Q(from_user=user, to_user_id__in=ids) | Q(to_user=user, from_user_id__in=ids)).values_list("from_user_id", "to_user_id", "status")
        for a, b, status in rows:
            other = b if a == user.pk else a
            if status == "accepted":
                result[other] = "connected"
            elif a == user.pk:
                result[other] = "sent"
            elif status == "pending":
                result[other] = "received"
        return result


class ProfileView(models.Model):
    """One row per viewer per day, so a refresh does not count twice."""

    profile_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile_views")
    viewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    day = models.DateField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["profile_user", "viewer", "day"], name="one_view_per_day")]


# ─────────────────────────────────────────────────────────────
# BLOCKING AND REPORTING MEMBERS
# A block works both ways: neither member can message, connect with or
# find the other, and their posts stop showing to each other.
# ─────────────────────────────────────────────────────────────
class Block(models.Model):
    blocker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocks_made")
    blocked = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocks_received")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["blocker", "blocked"], name="one_block_per_pair"),
            models.CheckConstraint(condition=~Q(blocker=F("blocked")), name="no_self_block"),
        ]

    def __str__(self):
        return f"{self.blocker} blocked {self.blocked}"

    @classmethod
    def ids(cls, user):
        """Everyone this member blocked or was blocked by."""
        rows = cls.objects.filter(Q(blocker=user) | Q(blocked=user)).values_list("blocker_id", "blocked_id")
        return {b if a == user.pk else a for a, b in rows}

    @classmethod
    def between(cls, a, b):
        return cls.objects.filter(Q(blocker=a, blocked=b) | Q(blocker=b, blocked=a)).exists()


REPORT_REASONS = [
    ("harassment", "Harassment or bullying"),
    ("spam", "Spam or scams"),
    ("fake", "Fake profile or pretending to be someone"),
    ("hate", "Hate or threats"),
    ("sexual", "Sexual or inappropriate content"),
    ("other", "Something else"),
]


class MemberReport(models.Model):
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reports_received")
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reports_made")
    reason = models.CharField(max_length=20, choices=REPORT_REASONS)
    note = models.TextField(max_length=600, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.reporter} reported {self.member}"
