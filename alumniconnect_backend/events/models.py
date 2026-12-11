import secrets
import uuid

from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from alumniconnect.validators import max_5mb

EVENT_STATUS = [
    ("pending", "Waiting for review"),
    ("published", "Published"),
    ("rejected", "Not approved"),
    ("cancelled", "Cancelled"),
]
PAYMENT_MODES = [
    ("free", "Free"),
    ("azampay", "Pay through Alumni Connect"),
    ("organiser", "Pay the organiser directly"),
]
PAYMENT_STATUS = [
    ("none", "Not needed"),
    ("pending", "Waiting for payment"),
    ("paid", "Paid"),
    ("failed", "Failed"),
]
PAY_WHEN = [("before", "Before the event"), ("during", "At the event"), ("after", "After the event")]
NETWORKS = [("mpesa", "M-Pesa"), ("mixx", "Mixx by Yas"), ("airtel", "Airtel Money"), ("halopesa", "HaloPesa"), ("azampesa", "AzamPesa"), ("bank", "Bank account")]
COLOURS = [("maroon", "Maroon"), ("teal", "Teal"), ("brass", "Brass")]


class EventType(models.Model):
    """Kinds of events. Each kind has its own registration statuses, for example Pending, Collected."""

    name = models.CharField(max_length=60, unique=True)
    statuses = models.CharField(
        max_length=200, default="Registered,Attended,Did not attend",
        help_text="Registration statuses separated by commas. The first one is given to new registrations.",
    )
    colour = models.CharField(max_length=10, choices=COLOURS, default="maroon")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name

    @property
    def status_list(self):
        items = [s.strip() for s in self.statuses.split(",") if s.strip()]
        return items or ["Registered"]

    @property
    def done_status(self):
        """The status for someone who came or collected: the second one, for example Attended or Collected."""
        items = self.status_list
        return items[1] if len(items) > 1 else items[0]

    @property
    def missed_status(self):
        """The status for someone who did not come: the third one, for example Did not attend. None when the kind has no such status."""
        items = self.status_list
        return items[2] if len(items) > 2 else None


class Event(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    title = models.CharField(max_length=140)
    slug = models.SlugField(max_length=160, unique=True, blank=True)
    event_type = models.ForeignKey(EventType, on_delete=models.PROTECT, related_name="events")
    description = models.TextField(blank=True)
    cover = models.ImageField(upload_to="events/", blank=True, validators=[max_5mb, FileExtensionValidator(["jpg", "jpeg", "png", "webp"])])
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)
    place = models.CharField(max_length=160)
    online_link = models.URLField(blank=True)
    capacity = models.PositiveIntegerField(null=True, blank=True, help_text="Leave empty for no limit")
    registration_open = models.BooleanField(default=True)
    fee = models.PositiveIntegerField(default=0, help_text="TSh per person. 0 means free.")
    payment_mode = models.CharField(max_length=10, choices=PAYMENT_MODES, default="free")
    pay_when = models.CharField(max_length=10, choices=PAY_WHEN, default="before", verbose_name="When people pay")
    organiser_name = models.CharField(max_length=80, blank=True, help_text="Name on the organiser's mobile money or bank account")
    organiser_network = models.CharField(max_length=10, choices=NETWORKS, blank=True)
    organiser_number = models.CharField(max_length=30, blank=True, help_text="Phone or account number people pay to")
    remind_reps = models.BooleanField(default=False, verbose_name="Ask class representatives to remind their classes to register")
    reps_reminded_at = models.DateTimeField(null=True, blank=True, editable=False)
    status = models.CharField(max_length=10, choices=EVENT_STATUS, default="pending")
    review_note = models.CharField(max_length=240, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="events_created")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["starts_at"]
        indexes = [models.Index(fields=["status", "starts_at"])]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:140] or "event"
            slug, n = base, 2
            while Event.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        if self.fee == 0:
            self.payment_mode = "free"
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("website:event_detail", args=[self.slug])

    # ─────────────────────────────────────────────────────────────
    # REVIEW RULE
    # A member's event goes live at once, unless people must pay before
    # the event. Paying at or after the event needs no review. Those wait for staff approval so nobody collects money
    # under the network's name without a check. Staff events go live at once.
    # ─────────────────────────────────────────────────────────────
    @property
    def needs_review(self):
        return self.fee > 0 and self.payment_mode != "free" and self.pay_when == "before"

    def apply_review_rule(self, by_staff):
        if by_staff:
            if self.status == "pending":
                self.status = "published"
            return
        if self.status in ("pending", "published"):
            self.status = "pending" if self.needs_review else "published"

    @property
    def is_paid(self):
        return self.fee > 0 and self.payment_mode != "free"

    @property
    def pay_open(self):
        """Fees paid at or after the event can be paid from the day of the event; fees before, any time."""
        if self.pay_when == "before":
            return True
        return timezone.localdate(self.starts_at) <= timezone.localdate()

    @property
    def collected(self):
        from django.db.models import Sum

        return self.registrations.filter(payment_status="paid", event__payment_mode="azampay").aggregate(n=Sum("amount"))["n"] or 0

    @property
    def paid_out(self):
        return self.payouts.aggregate(n=models.Sum("amount"))["n"] or 0

    @property
    def is_upcoming(self):
        return (self.ends_at or self.starts_at) >= timezone.now()

    @property
    def taken(self):
        return self.registrations.exclude(payment_status="failed").aggregate(n=models.Sum("people"))["n"] or 0

    @property
    def places_left(self):
        if self.capacity is None:
            return None
        return max(self.capacity - self.taken, 0)


class Registration(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="registrations")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="registrations")
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    member_id = models.CharField(max_length=20, blank=True)
    people = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=40)
    payment_status = models.CharField(max_length=10, choices=PAYMENT_STATUS, default="none")
    amount = models.PositiveIntegerField(default=0)
    payment_reference = models.CharField(max_length=60, blank=True)
    ticket_code = models.CharField(max_length=12, unique=True, editable=False)
    note = models.CharField(max_length=240, blank=True)
    added_by_staff = models.BooleanField(default=False)
    thanked_at = models.DateTimeField(null=True, blank=True)
    missed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["event", "user"], condition=models.Q(user__isnull=False), name="one_registration_per_member"),
        ]
        indexes = [models.Index(fields=["event", "status"])]

    def __str__(self):
        return f"{self.name} at {self.event}"

    def save(self, *args, **kwargs):
        if not self.ticket_code:
            code = secrets.token_hex(4).upper()
            while Registration.objects.filter(ticket_code=code).exists():
                code = secrets.token_hex(4).upper()
            self.ticket_code = code
        if not self.status:
            self.status = self.event.event_type.status_list[0]
        super().save(*args, **kwargs)


class EventPayout(models.Model):
    """Money collected for a member's event, sent from the alumni account to the organiser."""

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="payouts")
    amount = models.PositiveBigIntegerField()
    method = models.CharField(max_length=10, choices=NETWORKS)
    sent_to = models.CharField(max_length=60, help_text="Phone or account number the money went to")
    reference = models.CharField(max_length=60, help_text="The reference from the transfer")
    note = models.CharField(max_length=200, blank=True)
    paid_at = models.DateTimeField(default=timezone.now)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-paid_at"]

    def __str__(self):
        return f"{self.event} payout {self.reference}"
