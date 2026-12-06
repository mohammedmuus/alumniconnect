import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone

from alumniconnect.storage import private_storage


def message_file_path(instance, filename):
    return f"messages/{instance.conversation_id}/{filename}"


# ─────────────────────────────────────────────────────────────
# GROUPS
# Classmates groups hold one batch (one school, year and level) and can
# grow to 50. Connections groups are for people connected to whoever adds
# them and stay small, up to 20.
# ─────────────────────────────────────────────────────────────
GROUP_KINDS = [("classmates", "Classmates"), ("connections", "Connections")]
GROUP_LIMITS = {"classmates": 50, "connections": 20}
LEVELS = [("olevel", "Form 4 / Year 10"), ("alevel", "A-level / (yr12-13)")]


def group_photo_path(instance, filename):
    return f"groups/{instance.public_id}/{uuid.uuid4().hex[:10]}.jpg"


def new_invite_code():
    import secrets

    return secrets.token_urlsafe(9)


class ChatGroup(models.Model):
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(max_length=60)
    about = models.CharField(max_length=300, blank=True, help_text="What the group is about, shown at the top of the chat")
    photo = models.ImageField(upload_to=group_photo_path, storage=private_storage, blank=True, max_length=200)
    invite_code = models.CharField(max_length=20, unique=True, default=new_invite_code, editable=False)
    kind = models.CharField(max_length=12, choices=GROUP_KINDS)
    level = models.CharField(max_length=8, choices=LEVELS, blank=True)
    school = models.ForeignKey("profiles.School", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def limit(self):
        return GROUP_LIMITS[self.kind]

    @property
    def initials(self):
        words = [w for w in self.name.split() if w[:1].isalnum()]
        return "".join(w[0] for w in words[:2]).upper() or "G"

    @property
    def batch_label(self):
        if self.kind != "classmates" or not self.school_id:
            return ""
        return f"{self.school.name}, {dict(LEVELS).get(self.level, '')} {self.year}"


class GroupMember(models.Model):
    group = models.ForeignKey(ChatGroup, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chat_groups")
    admin = models.BooleanField(default=False)
    added_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-admin", "joined_at"]
        constraints = [models.UniqueConstraint(fields=["group", "user"], name="one_membership_per_group")]


class Conversation(models.Model):
    """
    A private conversation between two members, where the lower user id is
    always user_a, or the conversation of one group, where both are empty.
    """

    user_a = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    user_b = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    group = models.OneToOneField(ChatGroup, null=True, blank=True, on_delete=models.CASCADE, related_name="conversation")
    created_at = models.DateTimeField(auto_now_add=True)
    last_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-last_at"]
        constraints = [models.UniqueConstraint(fields=["user_a", "user_b"], name="one_conversation_per_pair")]

    @staticmethod
    def pair(a, b):
        return (a, b) if a.pk < b.pk else (b, a)

    @classmethod
    def find(cls, a, b):
        first, second = cls.pair(a, b)
        return cls.objects.filter(user_a=first, user_b=second).first()

    @classmethod
    def start(cls, a, b):
        first, second = cls.pair(a, b)
        return cls.objects.get_or_create(user_a=first, user_b=second)[0]

    @classmethod
    def of(cls, user):
        return cls.objects.filter(Q(user_a=user) | Q(user_b=user))

    @classmethod
    def any_of(cls, user):
        """Private conversations and group conversations the member takes part in."""
        return cls.objects.filter(Q(user_a=user) | Q(user_b=user) | Q(group__members__user=user))

    def other(self, user):
        return self.user_b if self.user_a_id == user.pk else self.user_a


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    body = models.TextField(max_length=2000, blank=True)
    file = models.FileField(upload_to=message_file_path, storage=private_storage, blank=True, max_length=200)
    file_name = models.CharField(max_length=120, blank=True)
    file_type = models.CharField(max_length=60, blank=True)
    seconds = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Length of a voice note")
    reply_to = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    share_kind = models.CharField(max_length=10, blank=True, help_text="post, job or mentor, for something shared into the chat")
    share_id = models.CharField(max_length=40, blank=True)
    comment = models.ForeignKey("feed.Comment", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                help_text="A post comment shared into the conversation")
    file_size = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True, help_text="Changes with reactions, reading and deleting, so open chats can catch up")
    read_at = models.DateTimeField(null=True, blank=True)
    emailed = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True, help_text="Deleted for everyone by the sender")
    hidden_for = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="+", help_text="Deleted for these people only")

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["conversation", "read_at"])]

    @property
    def is_deleted(self):
        return self.deleted_at is not None

    @property
    def extension(self):
        return self.file_name.rsplit(".", 1)[-1].lower() if "." in self.file_name else ""

    @property
    def doc_kind(self):
        """pdf, word, sheet, slides or text, for the colour and label of a document card."""
        ext = self.extension
        if ext == "pdf":
            return "pdf"
        if ext in ("doc", "docx"):
            return "word"
        if ext in ("xls", "xlsx", "csv"):
            return "sheet"
        if ext in ("ppt", "pptx"):
            return "slides"
        return "text"

    @property
    def size_label(self):
        size = self.file_size
        if size is None:
            try:
                size = self.file.size
            except (FileNotFoundError, ValueError, OSError):
                return ""
        if size >= 1024 * 1024:
            return f"{size / 1024 / 1024:.1f} MB"
        return f"{max(1, round(size / 1024))} KB"

    @property
    def is_image(self):
        return self.file_type.startswith("image/")

    @property
    def is_voice(self):
        return self.file_type.startswith("audio/")

    @property
    def kind(self):
        if not self.file:
            return "text"
        return "image" if self.is_image else "voice" if self.is_voice else "file"

    def preview(self):
        """One short line about the message, for quotes, lists and emails."""
        from feed.mentions import plain

        if self.deleted_at:
            return "Message deleted"
        if self.body:
            text = plain(self.body)
            return text[:120] + ("..." if len(text) > 120 else "")
        if self.share_kind:
            return {"post": "Shared a post", "job": "Shared a job", "mentor": "Shared a mentor"}.get(self.share_kind, "Shared a link")
        return {"image": "Photo", "voice": "Voice note", "file": self.file_name or "File"}.get(self.kind, "Shared a comment" if self.comment_id else "")


REACTIONS = [("like", "Like"), ("love", "Love"), ("laugh", "Laugh"), ("celebrate", "Celebrate"), ("sad", "Sad"), ("thanks", "Thanks")]


class Reaction(models.Model):
    """One reaction per person per message. Picking the same one again takes it off."""

    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="reactions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=12, choices=REACTIONS)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["message", "user"], name="one_reaction_per_person")]


def group_unread(user):
    """Unread messages in the member's groups, counted from where each one last read."""
    read = ConversationState.objects.filter(conversation=OuterRef("conversation_id"), user=user).values("read_upto")[:1]
    return (Message.objects.filter(conversation__group__members__user=user, deleted_at__isnull=True).exclude(sender=user)
            .annotate(upto=Coalesce(Subquery(read), 0)).filter(pk__gt=F("upto")).count())


def unread_count(user):
    private = Message.objects.filter(Q(conversation__user_a=user) | Q(conversation__user_b=user), read_at__isnull=True).exclude(sender=user).count()
    return private + group_unread(user)


def can_message(a, b):
    """
    Members write to each other once connected. Without a connection, a job
    application, a mentoring request or a registration for a member's event
    still lets the two people write about it. Removing a connection closes
    the conversation otherwise.
    """
    from events.models import Registration
    from jobs.models import JobApplication
    from mentoring.models import MentorRequest
    from network.models import Connection

    from network.models import Block

    if a.pk == b.pk or Block.between(a, b):
        return False
    conn = Connection.between(a, b)
    if conn is not None and conn.status == "accepted":
        return True
    pair = (Q(applicant=a, job__owner=b) | Q(applicant=b, job__owner=a))
    if JobApplication.objects.filter(pair).exists():
        return True
    if MentorRequest.objects.filter(Q(mentor=a, mentee=b) | Q(mentor=b, mentee=a)).exists():
        return True
    return Registration.objects.filter(Q(user=a, event__created_by=b) | Q(user=b, event__created_by=a)).exists()


class ConversationState(models.Model):
    """One member's own settings for a conversation: pinned to the top or muted."""

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="states")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    pinned_at = models.DateTimeField(null=True, blank=True)
    muted_until = models.DateTimeField(null=True, blank=True)
    read_upto = models.PositiveIntegerField(default=0, help_text="In a group, the last message this member has read")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["conversation", "user"], name="one_state_per_member")]

    @property
    def muted(self):
        return bool(self.muted_until and self.muted_until > timezone.now())
