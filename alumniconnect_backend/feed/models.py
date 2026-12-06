import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from alumniconnect.storage import private_storage

AUDIENCES = [("all", "All members"), ("school", "My school"), ("class", "My class"), ("me", "Only me")]
KINDS = [("post", "Post"), ("question", "Question"), ("job", "Job"), ("event", "Event")]
STATUSES = [("draft", "Draft"), ("published", "Published"), ("hidden", "Hidden by staff")]
MEDIA_KINDS = [("image", "Photo"), ("video", "Video"), ("file", "File")]
REPORT_REASONS = [("spam", "Spam or selling"), ("abuse", "Abusive or hateful"), ("false", "False information"), ("private", "Shares private details"), ("other", "Something else")]


def media_path(instance, filename):
    now = timezone.now()
    return f"posts/{now:%Y/%m}/{instance.id}.{filename.rsplit('.', 1)[-1].lower()}"


# ─────────────────────────────────────────────────────────────
# POSTS
# A post is seen by all members, the author's school or the
# author's class. The school and year are kept on the post so a
# later profile change does not widen who sees it.
# ─────────────────────────────────────────────────────────────
class Post(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="posts")
    kind = models.CharField(max_length=10, choices=KINDS, default="post")
    body = models.TextField(max_length=3000, blank=True)
    audience = models.CharField(max_length=10, choices=AUDIENCES, default="all")
    audience_school = models.ForeignKey("profiles.School", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    audience_year = models.PositiveSmallIntegerField(null=True, blank=True)
    job = models.ForeignKey("jobs.Job", null=True, blank=True, on_delete=models.CASCADE, related_name="posts")
    event = models.ForeignKey("events.Event", null=True, blank=True, on_delete=models.CASCADE, related_name="posts")
    status = models.CharField(max_length=10, choices=STATUSES, default="published")
    hidden_reason = models.CharField(max_length=200, blank=True)
    like_count = models.PositiveIntegerField(default=0)
    comment_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(default=timezone.now, db_index=True)
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-published_at"]
        indexes = [models.Index(fields=["status", "-published_at"]), models.Index(fields=["audience", "audience_school", "audience_year"])]

    def __str__(self):
        return f"{self.author}: {self.body[:40] or self.get_kind_display()}"

    @classmethod
    def visible_to(cls, user):
        """Published posts the member may see, plus all of their own, drafts and hidden ones included."""
        profile = user.profile
        schools = [s for s, _ in profile.classes]
        reach = Q(audience="all") | Q(audience="school", audience_school_id__in=schools)
        for school, year in profile.classes:
            reach |= Q(audience="class", audience_school_id=school, audience_year=year)
        from network.models import Block

        return cls.objects.filter((Q(status="published") & reach) | Q(author=user)).exclude(author_id__in=Block.ids(user))

    def set_audience(self, profile):
        self.audience_school_id, self.audience_year = profile.id_school.pk if profile.id_school else None, profile.id_year
        if self.audience in ("school", "class") and not self.audience_school_id:
            self.audience = "all"


class PostMedia(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="media")
    kind = models.CharField(max_length=10, choices=MEDIA_KINDS)
    file = models.FileField(upload_to=media_path, storage=private_storage, max_length=200)
    name = models.CharField(max_length=120)
    content_type = models.CharField(max_length=60)
    size = models.PositiveIntegerField(default=0)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    seconds = models.PositiveIntegerField(null=True, blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return self.name


class Comment(models.Model):
    """A comment on a post. A reply points to the comment it answers; replies stay one level deep."""

    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="post_comments")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="replies")
    body = models.TextField(max_length=1000)
    like_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["post", "parent"])]

    def __str__(self):
        return self.body[:40]


class Like(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="likes")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="post_likes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["post", "user"], name="one_like_per_member")]


class CommentLike(models.Model):
    comment = models.ForeignKey(Comment, on_delete=models.CASCADE, related_name="likes")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comment_likes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["comment", "user"], name="one_like_per_comment")]


class SaveFolder(models.Model):
    """A named folder for saved posts and jobs, like Instagram collections. Only its owner sees it."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="save_folders")
    name = models.CharField(max_length=40)
    created_at = models.DateTimeField(auto_now_add=True)

    MAX = 20

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["user", "name"], name="one_folder_name_per_member")]

    def __str__(self):
        return self.name


class SavedPost(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="saves")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_posts")
    created_at = models.DateTimeField(auto_now_add=True)
    folder = models.ForeignKey(SaveFolder, on_delete=models.SET_NULL, null=True, blank=True, related_name="posts")

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["post", "user"], name="one_save_per_member")]


class PostReport(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="reports")
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="post_reports")
    reason = models.CharField(max_length=10, choices=REPORT_REASONS)
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["post", "reporter"], name="one_report_per_member")]
