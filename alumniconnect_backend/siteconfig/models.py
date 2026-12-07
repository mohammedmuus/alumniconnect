import uuid

from django.conf import settings
from django.core.cache import cache
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone

from alumniconnect.validators import max_5mb

PNG_ONLY = FileExtensionValidator(["png"])
IMAGE_TYPES = FileExtensionValidator(["jpg", "jpeg", "png", "webp"])
VERSION = RegexValidator(r"^\d+\.\d+\.\d+$", "Use the form 1.4.0")

HOME_BLOCKS = ["Banner", "Upcoming events", "Feed", "People you may know", "Jobs for you", "Giving campaigns"]
FEATURES = ["Mentoring", "Jobs", "Events", "Chapters", "Messages", "Giving campaigns"]


class Singleton(models.Model):
    CACHE_KEY = ""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(self.CACHE_KEY)

    @classmethod
    def load(cls):
        obj = cache.get(cls.CACHE_KEY)
        if obj is None:
            obj, _ = cls.objects.get_or_create(pk=1)
            cache.set(cls.CACHE_KEY, obj, 300)
        return obj


class SiteSettings(Singleton):
    CACHE_KEY = "siteconfig:site"

    site_name = models.CharField(max_length=60, default="Alumni Connect")
    organisation_name = models.CharField(max_length=120, default="Alumni Connect")
    founded_year = models.PositiveSmallIntegerField(default=2026)
    short_description = models.CharField(max_length=200, default="Alumni Connect is the network for our graduates in Tanzania and abroad.")
    email = models.EmailField(default="info@alumniconnect.co.tz")
    phone = models.CharField(max_length=30, blank=True)
    whatsapp = models.CharField(max_length=30, blank=True, help_text="International format, for example 255712345678")
    office_hours = models.CharField(max_length=80, default="Mon to Fri, 8:00 to 17:00")
    address = models.CharField(max_length=160, default="Dar es Salaam, Tanzania")
    map_link = models.URLField(blank=True)
    facebook = models.URLField(blank=True)
    instagram = models.URLField(blank=True)
    linkedin = models.URLField(blank=True)
    x = models.URLField(blank=True, verbose_name="X")
    youtube = models.URLField(blank=True)
    tiktok = models.URLField(blank=True)
    play_link = models.URLField(blank=True, verbose_name="Google Play link")
    appstore_link = models.URLField(blank=True, verbose_name="App Store link")
    appgallery_link = models.URLField(blank=True, verbose_name="Huawei AppGallery link")
    apk_link = models.URLField(blank=True, verbose_name="Android APK download link", help_text="A direct download, such as the APK in a GitHub release.")
    show_app_section = models.BooleanField(default=True, verbose_name="Show the Get the app section")
    show_footer_badges = models.BooleanField(default=True, verbose_name="Show store badges in the footer")
    google_verification = models.CharField(max_length=120, blank=True, verbose_name="Google Search Console code")
    bing_verification = models.CharField(max_length=120, blank=True, verbose_name="Bing Webmaster code")
    share_text = models.CharField(max_length=200, default="Find classmates, events, jobs and mentors on Alumni Connect.")
    share_card = models.ImageField(upload_to="site/", blank=True, validators=[max_5mb, IMAGE_TYPES], help_text="1200 by 630")
    logo = models.ImageField(upload_to="site/", blank=True, validators=[max_5mb, PNG_ONLY], help_text="PNG used in emails and ID cards")
    site_icon = models.ImageField(upload_to="site/", blank=True, validators=[max_5mb, PNG_ONLY], help_text="512 by 512 PNG")
    hero_image = models.ImageField(upload_to="site/", blank=True, validators=[max_5mb, IMAGE_TYPES], help_text="Wide photo behind the top of the home page")
    sender_name = models.CharField(max_length=60, default="Alumni Connect")
    reply_to = models.EmailField(default="info@alumniconnect.co.tz")
    email_footer = models.CharField(max_length=160, default="Alumni Connect, Dar es Salaam")
    mobile_money = models.TextField(blank=True, help_text="One line each, for example M-Pesa 0754 000 000, Alumni Connect")
    privacy_text = models.TextField(blank=True)
    terms_text = models.TextField(blank=True)
    community_text = models.TextField(blank=True)
    child_safety_text = models.TextField(blank=True)
    deletion_text = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)
    site_open = models.BooleanField(default=True, verbose_name="Site open to the public")
    joining_open = models.BooleanField(default=True, verbose_name="New members can join")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "site settings"

    @property
    def whatsapp_link(self):
        digits = "".join(ch for ch in self.whatsapp if ch.isdigit())
        return f"https://wa.me/{digits}" if digits else ""

    @property
    def bank_accounts(self):
        """The accounts donors see in pledge emails, pages and the app."""
        return list(BankAccount.objects.filter(shown=True))


# ─────────────────────────────────────────────────────────────
# BANK ACCOUNTS FOR PLEDGES
# ─────────────────────────────────────────────────────────────
CURRENCIES = [("TZS", "TZS"), ("USD", "USD"), ("EUR", "EUR"), ("GBP", "GBP"), ("KES", "KES")]


class BankAccount(models.Model):
    bank_name = models.CharField(max_length=80)
    account_name = models.CharField(max_length=120)
    account_number = models.CharField(max_length=40)
    branch = models.CharField(max_length=80, blank=True)
    swift = models.CharField(max_length=20, blank=True, verbose_name="SWIFT code", help_text="For transfers from abroad")
    currency = models.CharField(max_length=3, choices=CURRENCIES, default="TZS")
    shown = models.BooleanField(default=True, verbose_name="Show to donors")
    order = models.PositiveSmallIntegerField(default=0, help_text="Lower numbers show first")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "pk"]

    def __str__(self):
        return f"{self.bank_name} {self.currency} {self.account_number}"


def default_layout():
    return [{"label": label, "on": True} for label in HOME_BLOCKS]


def default_features():
    return {label: True for label in FEATURES}


class AppControl(Singleton):
    """What the apps read when they open. Changes here need no new app release."""

    CACHE_KEY = "siteconfig:app"

    home_layout = models.JSONField(default=default_layout)
    features = models.JSONField(default=default_features)
    min_android = models.CharField(max_length=12, default="1.0.0", validators=[VERSION], verbose_name="Lowest Android version allowed")
    min_ios = models.CharField(max_length=12, default="1.0.0", validators=[VERSION], verbose_name="Lowest iOS version allowed")
    unread_email_minutes = models.PositiveSmallIntegerField(default=15, validators=[MinValueValidator(5), MaxValueValidator(1440)], verbose_name="Unread message email after (minutes)")
    background_check_minutes = models.PositiveSmallIntegerField(default=15, validators=[MinValueValidator(15), MaxValueValidator(720)], verbose_name="App background check (minutes)")
    digest_time = models.TimeField(default="18:00", verbose_name="Daily digest email time")
    support_whatsapp = models.CharField(max_length=30, blank=True, verbose_name="Support WhatsApp number")
    banner = models.CharField(max_length=160, blank=True, verbose_name="Banner shown at the top of the apps")
    news_title = models.CharField(max_length=80, blank=True, verbose_name="Update tour title", help_text="For example What is new in Alumni Connect")
    news_steps = models.TextField(max_length=1200, blank=True, verbose_name="Update tour", help_text="One change per line, up to 5. Members see it once after you save a change here.")
    news_version = models.PositiveIntegerField(default=0, editable=False)
    version = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "app control"


class SecuritySettings(Singleton):
    CACHE_KEY = "siteconfig:security"

    lock_after = models.PositiveSmallIntegerField(default=3, validators=[MinValueValidator(3), MaxValueValidator(10)], verbose_name="Wrong passwords before lock")
    lock_minutes = models.PositiveSmallIntegerField(default=15, validators=[MinValueValidator(5), MaxValueValidator(1440)], verbose_name="Lock for (minutes)")
    idle_minutes = models.PositiveSmallIntegerField(default=30, validators=[MinValueValidator(5), MaxValueValidator(480)], verbose_name="Sign out staff when idle (minutes)")
    staff_code = models.BooleanField(default=True, verbose_name="Emailed code at staff sign in")
    new_device_alert = models.BooleanField(default=True, verbose_name="Alert email for a new device")
    auto_block = models.BooleanField(default=True, verbose_name="Block an address after 10 failed sign ins")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "security settings"


# ─────────────────────────────────────────────────────────────
# BACKUPS
# Made only when a superuser asks for one, kept outside the public media
# folder and handed out only through the management portal.
# ─────────────────────────────────────────────────────────────
BACKUP_STATES = [("making", "Being made"), ("ready", "Ready"), ("failed", "Failed")]


class Backup(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    state = models.CharField(max_length=10, choices=BACKUP_STATES, default="making")
    file_name = models.CharField(max_length=120, blank=True)
    size = models.PositiveBigIntegerField(default=0)
    summary = models.CharField(max_length=300, blank=True)
    error = models.CharField(max_length=300, blank=True)
    made_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Backup {timezone.localtime(self.created_at):%Y-%m-%d %H:%M}"

    @property
    def size_label(self):
        size = float(self.size)
        for unit in ("bytes", "KB", "MB", "GB"):
            if size < 1024 or unit == "GB":
                return f"{size:.0f} {unit}" if unit == "bytes" else f"{size:.1f} {unit}"
            size /= 1024


# ─────────────────────────────────────────────────────────────
# PAYMENT GATEWAY KEYS
# Entered by a super admin in Management. Secrets are kept encrypted and
# are never shown again; a blank box keeps what is saved. "Use the server
# file" keeps reading the values from .env.
# ─────────────────────────────────────────────────────────────
AZAMPAY_MODES = [("", "Use the server file (.env)"), ("sandbox", "Sandbox, test payments only"), ("live", "Live, real money")]
SELCOM_MODES = [("", "Use the server file (.env)"), ("off", "Off"), ("live", "Live, real money")]


class PaymentKeys(Singleton):
    CACHE_KEY = "siteconfig:payments"
    SECRETS = ["azampay_client_secret", "azampay_api_key", "azampay_callback_token", "selcom_api_key", "selcom_api_secret", "selcom_webhook_token"]

    azampay_mode = models.CharField(max_length=8, choices=AZAMPAY_MODES, blank=True, verbose_name="AzamPay mode")
    azampay_app_name = models.CharField(max_length=80, blank=True, verbose_name="AzamPay app name")
    azampay_client_id = models.CharField(max_length=120, blank=True, verbose_name="AzamPay client ID")
    azampay_client_secret = models.TextField(blank=True, editable=False)
    azampay_api_key = models.TextField(blank=True, editable=False)
    azampay_callback_token = models.TextField(blank=True, editable=False)
    selcom_mode = models.CharField(max_length=8, choices=SELCOM_MODES, blank=True, verbose_name="Selcom mode")
    selcom_vendor = models.CharField(max_length=60, blank=True, verbose_name="Selcom vendor (till) number")
    selcom_api_key = models.TextField(blank=True, editable=False)
    selcom_api_secret = models.TextField(blank=True, editable=False)
    selcom_webhook_token = models.TextField(blank=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        verbose_name = "payment keys"

    @staticmethod
    def _box():
        import base64
        import hashlib

        from cryptography.fernet import Fernet

        key = hashlib.sha256((settings.SECRET_KEY + ":payment-keys").encode()).digest()
        return Fernet(base64.urlsafe_b64encode(key))

    def reveal(self, field):
        raw = getattr(self, field, "")
        if not raw:
            return ""
        from cryptography.fernet import InvalidToken

        try:
            return self._box().decrypt(raw.encode()).decode()
        except InvalidToken:
            return ""

    def keep(self, field, value):
        setattr(self, field, self._box().encrypt(value.encode()).decode() if value else "")

    def hint(self, field):
        value = self.reveal(field)
        return f"Saved, ends in {value[-4:]}" if len(value) >= 8 else ("Saved" if value else "Not set")


# ─────────────────────────────────────────────────────────────
# MESSAGES FROM THE WEBSITE CONTACT FORM
# ─────────────────────────────────────────────────────────────
class ContactMessage(models.Model):
    name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    subject = models.CharField(max_length=150, blank=True)
    message = models.TextField(max_length=3000)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    handled_at = models.DateTimeField(null=True, blank=True)
    handled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name}: {self.subject or self.message[:40]}"

