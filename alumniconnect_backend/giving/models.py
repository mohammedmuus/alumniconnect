import secrets
import uuid

from django.conf import settings
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models
from django.db.models import Sum
from django.urls import reverse
from django.utils.text import slugify

from alumniconnect.storage import private_storage
from alumniconnect.validators import max_5mb

DONATION_STATUS = [("pending", "Waiting"), ("paid", "Paid"), ("failed", "Failed")]
DONATION_METHODS = [("azampay", "Mobile money (AzamPay)"), ("selcom", "Card or mobile money (Selcom)"), ("bank", "Bank transfer"), ("mobile", "Mobile money to the office"), ("cash", "Cash")]
MNO_PROVIDERS = [("Mpesa", "M-Pesa"), ("Tigo", "Mixx by Yas"), ("Airtel", "Airtel Money"), ("Halopesa", "HaloPesa"), ("Azampesa", "AzamPesa")]
PAYMENT_PURPOSES = [("donation", "Donation"), ("event", "Event fee")]
GATEWAYS = [("azampay", "AzamPay"), ("selcom", "Selcom")]
PLEDGE_CHANNELS = [("office", "In person at the alumni office"), ("transfer", "Bank transfer or mobile money")]
PLEDGE_STATUS = [("open", "Waiting"), ("received", "Received"), ("cancelled", "Cancelled")]


class Campaign(models.Model):
    """A giving campaign. It shows on the website until it reaches its goal or is closed."""

    title = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    summary = models.CharField(max_length=300)
    description = models.TextField(blank=True)
    goal = models.PositiveBigIntegerField(validators=[MinValueValidator(1000)], help_text="TSh")
    impact_label = models.CharField(max_length=40, blank=True, help_text="For example Students covered")
    impact_value = models.PositiveIntegerField(null=True, blank=True)
    cover = models.ImageField(upload_to="campaigns/", blank=True, validators=[max_5mb, FileExtensionValidator(["jpg", "jpeg", "png", "webp"])])
    is_active = models.BooleanField(default=True)
    pledge_deadline = models.DateField(null=True, blank=True, verbose_name="Pledges due by",
                                       help_text="Members with open pledges get a reminder email each day until the day before this date.")
    order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "-created_at"]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:120] or "campaign"
            slug, n = base, 2
            while Campaign.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("website:campaign_detail", args=[self.slug])

    @property
    def raised(self):
        return self.donations.filter(status="paid").aggregate(n=Sum("amount"))["n"] or 0

    @property
    def givers(self):
        return self.donations.filter(status="paid").count()

    @property
    def percent(self):
        return min(100, int(self.raised * 100 / self.goal)) if self.goal else 0

    @property
    def is_complete(self):
        return self.raised >= self.goal


class Donation(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT, related_name="donations")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="donations")
    name = models.CharField(max_length=120)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    amount = models.PositiveBigIntegerField(validators=[MinValueValidator(500)])
    anonymous = models.BooleanField(default=False)
    method = models.CharField(max_length=10, choices=DONATION_METHODS, default="azampay")
    status = models.CharField(max_length=10, choices=DONATION_STATUS, default="pending")
    reference = models.CharField(max_length=20, unique=True, editable=False)
    note = models.CharField(max_length=240, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["campaign", "status"])]

    def __str__(self):
        return self.reference

    def save(self, *args, **kwargs):
        if not self.reference:
            ref = "AC-DN-" + secrets.token_hex(4).upper()
            while Donation.objects.filter(reference=ref).exists():
                ref = "AC-DN-" + secrets.token_hex(4).upper()
            self.reference = ref
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        return "Anonymous" if self.anonymous else self.name


def proof_path(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    return f"pledge-proofs/{instance.pk}/{secrets.token_hex(8)}.{ext}"


class Pledge(models.Model):
    """
    A promise to give later: in person at the alumni office, or by bank
    transfer or mobile money using the pledge ID as the reference. When the
    money arrives the team marks it received and it becomes a paid gift.
    """

    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT, related_name="pledges")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="pledges")
    name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    amount = models.PositiveBigIntegerField(validators=[MinValueValidator(1000)])
    anonymous = models.BooleanField(default=False)
    channel = models.CharField(max_length=10, choices=PLEDGE_CHANNELS)
    status = models.CharField(max_length=10, choices=PLEDGE_STATUS, default="open")
    reference = models.CharField(max_length=20, unique=True, editable=False)
    donation = models.OneToOneField(Donation, null=True, blank=True, on_delete=models.SET_NULL, related_name="pledge")
    note = models.CharField(max_length=240, blank=True)
    proof = models.FileField(upload_to=proof_path, storage=private_storage, blank=True, max_length=200,
                             validators=[max_5mb, FileExtensionValidator(["jpg", "jpeg", "png", "webp", "pdf"])])
    proof_note = models.CharField(max_length=240, blank=True)
    proof_at = models.DateTimeField(null=True, blank=True)
    reminded_at = models.DateTimeField(null=True, blank=True)
    reminders_sent = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["campaign", "status"])]

    def __str__(self):
        return self.reference

    def save(self, *args, **kwargs):
        if not self.reference:
            ref = "AC-PL-" + secrets.token_hex(3).upper()
            while Pledge.objects.filter(reference=ref).exists():
                ref = "AC-PL-" + secrets.token_hex(3).upper()
            self.reference = ref
        super().save(*args, **kwargs)


class Payment(models.Model):
    """One checkout, through AzamPay or Selcom. Settled only by what the payment service says, never by the browser."""

    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    external_id = models.CharField(max_length=40, unique=True, editable=False)
    purpose = models.CharField(max_length=10, choices=PAYMENT_PURPOSES)
    donation = models.ForeignKey(Donation, null=True, blank=True, on_delete=models.CASCADE, related_name="payments")
    registration = models.ForeignKey("events.Registration", null=True, blank=True, on_delete=models.CASCADE, related_name="payments")
    amount = models.PositiveBigIntegerField()
    phone = models.CharField(max_length=20, blank=True)
    provider = models.CharField(max_length=12, choices=MNO_PROVIDERS, blank=True)
    gateway = models.CharField(max_length=10, choices=GATEWAYS, default="azampay")
    checkout_url = models.URLField(max_length=500, blank=True)
    status = models.CharField(max_length=10, choices=DONATION_STATUS, default="pending")
    provider_reference = models.CharField(max_length=80, blank=True)
    message = models.CharField(max_length=240, blank=True)
    callback = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.external_id:
            self.external_id = "AC" + secrets.token_hex(10).upper()
        super().save(*args, **kwargs)
