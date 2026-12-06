import secrets
import uuid
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone

# ─────────────────────────────────────────────────────────────
# STAFF PERMISSION AREAS
# Each staff group holds view, add, change and delete for every area.
# Super admins (is_superuser) can do everything.
# ─────────────────────────────────────────────────────────────
AREAS = [
    ("members", "Members"),
    ("events", "Events and registrations"),
    ("content", "Blog, stories, testimonials and partners"),
    ("giving", "Campaigns and donations"),
    ("app", "App control"),
    ("site", "Site settings"),
    ("staff", "Staff users and groups"),
    ("security", "Security"),
    ("audit", "Audit log"),
]
ACTIONS = ["view", "add", "change", "delete"]


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("An email address is required")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self._create_user(email, password, **extra)


class StaffGroup(models.Model):
    name = models.CharField(max_length=60, unique=True)
    about = models.CharField(max_length=200, blank=True)
    perms = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def allows(self, area, action):
        return action in self.perms.get(area, [])


class User(AbstractUser):
    """Members and staff share one table. Staff carry is_staff and a staff group."""

    username = None
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, blank=True)
    staff_group = models.ForeignKey(StaffGroup, null=True, blank=True, on_delete=models.SET_NULL, related_name="users")
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    failed_logins = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]
    objects = UserManager()

    class Meta:
        ordering = ["first_name", "last_name"]

    def __str__(self):
        return self.get_full_name() or self.email

    @property
    def initials(self):
        parts = [p for p in [self.first_name, self.last_name] if p]
        return "".join(p[0] for p in parts).upper() or self.email[:1].upper()

    def can(self, area, action="view"):
        if not self.is_active or not self.is_staff:
            return False
        if self.is_superuser:
            return True
        return bool(self.staff_group and self.staff_group.allows(area, action))

    def is_locked(self):
        return bool(self.locked_until and self.locked_until > timezone.now())


class LoginCode(models.Model):
    """Six digit code emailed at staff sign in. Stored hashed, used once."""

    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="login_codes")
    code_hash = models.CharField(max_length=200)
    purpose = models.CharField(max_length=20, default="staff_login")
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)

    LIFETIME = timedelta(minutes=10)
    MAX_ATTEMPTS = 5

    @classmethod
    def issue(cls, user, purpose="staff_login"):
        cls.objects.filter(user=user, purpose=purpose, used_at__isnull=True).update(used_at=timezone.now())
        code = f"{secrets.randbelow(1000000):06d}"
        obj = cls.objects.create(user=user, purpose=purpose, code_hash=make_password(code))
        return obj, code

    def is_valid(self):
        return self.used_at is None and self.attempts < self.MAX_ATTEMPTS and timezone.now() - self.created_at < self.LIFETIME

    def verify(self, code):
        if not self.is_valid():
            return False
        self.attempts += 1
        ok = check_password(code, self.code_hash)
        if ok:
            self.used_at = timezone.now()
        self.save(update_fields=["attempts", "used_at"])
        return ok

