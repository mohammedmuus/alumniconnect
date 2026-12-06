from django.db import transaction
from django.db.models import Exists, F, OuterRef
from django.db.models.functions import Greatest
from django.urls import reverse
from django.utils import timezone

from alumniconnect.ratelimit import over_limit
from notifications.models import notify
from tastes import services as tastes

from .forms import CommentForm, EditForm, PostForm, ReportForm
from .mentions import clean as clean_mentions, mentioned, notify_mentions, plain
from .models import AUDIENCES, Comment, CommentLike, Like, Post, PostMedia, PostReport, SavedPost
from .uploads import MAX_FILES, UploadError, check


# ─────────────────────────────────────────────────────────────
# POSTS
# One set of rules for the member portal and the apps.
# Each function returns (result, error message).
# ─────────────────────────────────────────────────────────────
def can_see(post):
    return lambda person: Post.visible_to(person).filter(pk=post.pk, status="published").exists()


def tell_mentioned(post, by, before=""):
    notify_mentions(post.body, by, "a post", reverse("feed:detail", args=[post.pk]), can_see(post), before)


def create_post(user, data, files):
    if over_limit(f"post:{user.pk}", 20, 3600):
        return None, "You have posted a lot in the last hour. Please try again later."
    form = PostForm(data)
    if not form.is_valid():
        return None, "Please check the post and try again."
    clean = form.cleaned_data
    body = clean["body"].strip()
    if not body and not files:
        return None, "Write something or add a photo, video or file."
    if len(files) > MAX_FILES:
        return None, f"Add up to {MAX_FILES} files at a time."
    checked = []
    try:
        for upload in files:
            checked.append(check(upload))
    except UploadError as exc:
        return None, str(exc)
    draft = clean["action"] == "draft"
    saved = []
    try:
        with transaction.atomic():
            post = Post(author=user, kind=clean["kind"], body=clean_mentions(body), audience=clean["audience"], status="draft" if draft else "published")
            post.set_audience(user.profile)
            post.save()
            for order, item in enumerate(checked):
                media = PostMedia(post=post, kind=item["kind"], name=item["name"], content_type=item["content_type"], size=item["size"],
                                  width=item.get("width"), height=item.get("height"), seconds=item.get("seconds"), order=order)
                media.file.save(item["name"], item["content"], save=False)
                saved.append(media.file.name)
                media.save()
    except Exception:
        storage = PostMedia._meta.get_field("file").storage
        for name in saved:
            storage.delete(name)
        raise
    if not draft:
        tell_mentioned(post, user)
    return post, None


def publish_post(post, user):
    post.status, post.published_at = "published", timezone.now()
    post.save(update_fields=["status", "published_at"])
    tell_mentioned(post, user)
    return post


def edit_post(post, user, data):
    form = EditForm(data)
    if not form.is_valid():
        return None, "Posts can be up to 3000 characters."
    body = form.cleaned_data["body"].strip()
    if not body and not post.media.exists():
        return None, "Write something in the post."
    before = post.body
    post.body, post.edited_at = clean_mentions(body), timezone.now()
    post.save(update_fields=["body", "edited_at"])
    if post.status == "published":
        tell_mentioned(post, user, before)
    return post, None


def set_audience(post, user, choice):
    if choice not in dict(AUDIENCES):
        return None, "Choose who can see this post."
    post.audience = choice
    post.set_audience(user.profile)
    post.save(update_fields=["audience", "audience_school", "audience_year"])
    label = "Only you can see this post now." if post.audience == "me" else f"{post.get_audience_display()} can see this post now."
    return post, label


def toggle_like(post, user):
    obj, created = Like.objects.get_or_create(post=post, user=user)
    if created:
        Post.objects.filter(pk=post.pk).update(like_count=F("like_count") + 1)
        tastes.learn_from_post(user, post, "like")
    else:
        obj.delete()
        Post.objects.filter(pk=post.pk, like_count__gt=0).update(like_count=F("like_count") - 1)
    post.refresh_from_db(fields=["like_count"])
    return created, post.like_count


def toggle_save(post, user):
    obj, created = SavedPost.objects.get_or_create(post=post, user=user)
    if created:
        tastes.learn_from_post(user, post, "save")
    else:
        obj.delete()
    return created


def report_post(post, user, data):
    if post.author_id == user.pk:
        return False, "You cannot report your own post."
    if over_limit(f"report:{user.pk}", 20, 86400):
        return False, "Please try again tomorrow."
    form = ReportForm(data)
    if not form.is_valid():
        return False, "Choose a reason."
    PostReport.objects.get_or_create(post=post, reporter=user, defaults=form.cleaned_data)
    return True, "Thank you. The team will look at this post."


# ─────────────────────────────────────────────────────────────
# JOBS AND EVENTS ON THE FEED
# ─────────────────────────────────────────────────────────────
def share_event(event):
    """Puts a published member event on the feed once, under the organiser's name."""
    if event.status != "published" or event.created_by is None or not hasattr(event.created_by, "profile"):
        return None
    if Post.objects.filter(event=event).exists():
        return None
    post = Post(author=event.created_by, kind="event", event=event, body=(event.description or "")[:600])
    post.set_audience(event.created_by.profile)
    post.audience = "all"
    post.save()
    return post


def share_job(job):
    """Puts a member's new job on the feed once."""
    if job.status != "open" or job.owner is None or not hasattr(job.owner, "profile"):
        return None
    if Post.objects.filter(job=job).exists():
        return None
    post = Post(author=job.owner, kind="job", job=job, body=f"We are hiring: {job.title} at {job.workplace}, {job.location}.", published_at=job.created_at)
    post.set_audience(job.owner.profile)
    post.audience = "all"
    post.save()
    return post


# ─────────────────────────────────────────────────────────────
# COMMENTS
# ─────────────────────────────────────────────────────────────
def comment_tree(user, post, q=""):
    """Top comments with their replies. A search keeps the threads where the comment or one of its replies matches."""
    base = Comment.objects.filter(post=post).select_related("author__profile").annotate(
        liked=Exists(CommentLike.objects.filter(comment=OuterRef("pk"), user=user)))
    every = list(base.order_by("created_at")[:600])
    top = [c for c in every if c.parent_id is None]
    replies = {}
    for c in every:
        if c.parent_id:
            replies.setdefault(c.parent_id, []).append(c)
    if q:
        words = q.lower()
        for c in every:
            c.hit = words in plain(c.body).lower() or words in c.author.get_full_name().lower()
        top = [c for c in top if c.hit or any(r.hit for r in replies.get(c.pk, []))]
    for c in top:
        c.reply_list = replies.get(c.pk, [])
        # Replies start folded; a search match inside a thread opens it.
        c.open = any(getattr(r, "hit", False) for r in c.reply_list)
    return top, len(every)


def add_comment(user, post, data):
    """Adds a comment or a reply. A reply to a reply joins the same thread. Returns (comment, error)."""
    if over_limit(f"comment:{user.pk}", 60, 3600):
        return None, "You have commented a lot in the last hour. Please try again later."
    form = CommentForm(data)
    if not form.is_valid():
        return None, form.errors["body"][0]
    parent = None
    raw_parent = str(data.get("parent", "") or "")
    if raw_parent:
        parent = Comment.objects.filter(pk=raw_parent if raw_parent.isdigit() else 0, post=post).select_related("author").first()
        if parent is None:
            return None, "That comment is no longer there."
    replying_to = parent
    if parent and parent.parent_id:
        parent = parent.parent
    comment = Comment.objects.create(post=post, author=user, parent=parent, body=clean_mentions(form.cleaned_data["body"]))
    Post.objects.filter(pk=post.pk).update(comment_count=F("comment_count") + 1)
    post.refresh_from_db(fields=["comment_count"])
    link = f"{reverse('feed:detail', args=[post.pk])}#c-{comment.pk}"
    see = can_see(post)
    named = {u.pk for u in mentioned(comment.body)}
    if replying_to and replying_to.author_id != user.pk and replying_to.author_id not in named and see(replying_to.author):
        notify(replying_to.author, "post", f"{user} replied to your comment.", link, actor=user,
               email_subject=f"{user.get_full_name()} replied to your comment", button="See the reply",
               email_lines=[f"{user.get_full_name()} replied to your comment.", plain(comment.body)[:200]])
    notify_mentions(comment.body, user, "a comment", link, see)
    tastes.learn_from_post(user, post, "comment")
    comment.liked = False
    return comment, None


def toggle_comment_like(comment, user):
    obj, created = CommentLike.objects.get_or_create(comment=comment, user=user)
    if created:
        Comment.objects.filter(pk=comment.pk).update(like_count=F("like_count") + 1)
    else:
        obj.delete()
        Comment.objects.filter(pk=comment.pk, like_count__gt=0).update(like_count=F("like_count") - 1)
    comment.refresh_from_db(fields=["like_count"])
    return created, comment.like_count


def delete_comment(comment):
    """Removes a comment and its replies and keeps the post's count right. Returns the new count."""
    post_id = comment.post_id
    removed = 1 + comment.replies.count()
    comment.delete()
    Post.objects.filter(pk=post_id).update(comment_count=Greatest(F("comment_count") - removed, 0))
    return Post.objects.values_list("comment_count", flat=True).get(pk=post_id)


def share_comment(me, comment, to, note):
    """Sends one comment to a connection's inbox. Returns (ok, message)."""
    from messaging.models import Conversation, Message, can_message
    from messaging.views import _email_new_message

    if to is None or not can_message(me, to):
        return False, "Choose someone you are connected with."
    if not can_see(comment.post)(to):
        return False, f"{to.first_name} cannot see this post, so the comment cannot be shared with them."
    if over_limit(f"msg:{me.pk}", 120, 3600):
        return False, "You have sent many messages in the last hour. Please wait a little."
    conv = Conversation.start(me, to)
    msg = Message.objects.create(conversation=conv, sender=me, body=(note or "").strip()[:500], comment=comment, emailed=True)
    Conversation.objects.filter(pk=conv.pk).update(last_at=msg.created_at)
    _email_new_message(me, to, msg)
    return True, f"Sent to {to.first_name}."


def member_photos(viewer, author):
    """Photos from the author's published posts that the viewer may see, newest first."""
    from .models import PostMedia

    posts = Post.visible_to(viewer).filter(author=author, status="published")
    return PostMedia.objects.filter(kind="image", post__in=posts).select_related("post").order_by("-post__published_at", "order")


def post_by_id(user, pk):
    """A post the member can see, or None."""
    return Post.visible_to(user).filter(status="published", pk=pk).select_related("job", "event").first()


def seen(user, ids, opened=False):
    """Posts the member stayed on long enough to read, or opened. Each counts a little towards their tastes."""
    action = "open" if opened else "view"
    for post in Post.visible_to(user).filter(status="published", pk__in=list(ids)[:30]).exclude(author=user).select_related("job", "event"):
        tastes.learn_from_post(user, post, action)
