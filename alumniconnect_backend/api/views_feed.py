import uuid

from django.core.cache import cache
from django.shortcuts import get_object_or_404
from django.utils.dateparse import parse_datetime
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from accounts.models import User
from feed import services
from feed.models import Comment, Post, PostMedia
from feed.views import FILTERS, annotated, feed_page, serve_media
from network.models import Block
from tastes import services as tastes

from . import serial
from .base import fail, ok, page_of


def _live(request, pk):
    return get_object_or_404(Post.visible_to(request.user).filter(status="published"), pk=pk)


def _mine(request, pk):
    return get_object_or_404(Post.objects.exclude(status="hidden"), pk=pk, author=request.user)


def _one(request, post):
    post = annotated(request.user, Post.objects.filter(pk=post.pk)).get()
    return serial.post(request, post, request.user)


# ─────────────────────────────────────────────────────────────
# FEED
# ─────────────────────────────────────────────────────────────
@api_view(["GET"])
def feed(request):
    filt = request.query_params.get("f", "all")
    before = parse_datetime(request.query_params.get("before", "") or "")
    posts, more, cursor = feed_page(request.user, filt, before)
    drafts = []
    if filt == "all" and not before:
        drafts = [serial.post(request, p, request.user) for p in annotated(request.user, Post.objects.filter(author=request.user, status="draft"))[:5]]
    return ok({"posts": [serial.post(request, p, request.user) for p in posts], "drafts": drafts, "has_more": more, "before": cursor,
               "filters": [{"key": k, "label": label} for k, label in FILTERS]})


@api_view(["GET"])
def member_posts(request, public_id):
    author = get_object_or_404(User, public_id=public_id, is_active=True)
    before = parse_datetime(request.query_params.get("before", "") or "")
    qs = Post.visible_to(request.user).filter(author=author, status="published")
    if before:
        qs = qs.filter(published_at__lt=before)
    posts = list(annotated(request.user, qs)[:21])
    more = len(posts) > 20
    posts = posts[:20]
    return ok({"posts": [serial.post(request, p, request.user) for p in posts], "has_more": more,
               "before": posts[-1].published_at.isoformat() if posts and more else ""})


@api_view(["GET"])
def member_photos(request, public_id):
    """A member's photos you can see, newest first, 24 a page, for the grid on their profile."""
    author = get_object_or_404(User, public_id=public_id, is_active=True)
    if author != request.user and Block.between(author, request.user):
        return ok({"photos": [], "has_more": False, "page": 1, "total": 0})
    page, meta = page_of(request, services.member_photos(request.user, author), 24)
    return ok({"photos": [{**serial.media(request, m), "post": str(m.post_id)} for m in page.object_list], **meta})


@api_view(["GET", "POST", "DELETE"])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def post_detail(request, pk):
    if request.method == "DELETE":
        get_object_or_404(Post, pk=pk, author=request.user).delete()
        return ok(message="Post deleted.")
    if request.method == "POST":
        post, error = services.edit_post(_mine(request, pk), request.user, request.data)
        if error:
            return fail(error)
        return ok({"post": _one(request, post)}, "Post updated.")
    post = Post.objects.filter(pk=pk).first()
    if post is None or not (post.author_id == request.user.pk or Post.visible_to(request.user).filter(pk=pk, status="published").exists()):
        return fail("This post is not available.", 404)
    if post.author_id != request.user.pk:
        services.seen(request.user, [post.pk], opened=True)
    return ok({"post": _one(request, post)})


@api_view(["POST"])
def post_fewer(request, pk):
    """See fewer posts like this."""
    tastes.fewer(request.user, _live(request, pk))
    cache.delete(f"foryou:{request.user.pk}")
    return ok(message="You will see fewer posts like this.")


@api_view(["POST"])
def posts_seen(request):
    """{"ids": [...]} posts the member stayed on for a few seconds."""
    ids = []
    for raw in (request.data.get("ids") or [])[:30]:
        try:
            ids.append(uuid.UUID(str(raw)))
        except ValueError:
            continue
    services.seen(request.user, ids)
    return ok()


@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def post_create(request):
    post, error = services.create_post(request.user, request.data, request.FILES.getlist("files"))
    if error:
        return fail(error)
    draft = post.status == "draft"
    return ok({"post": _one(request, post)}, "Your draft is saved." if draft else "Your post is up.", 201)


@api_view(["POST"])
def post_publish(request, pk):
    post = get_object_or_404(Post, pk=pk, author=request.user, status="draft")
    services.publish_post(post, request.user)
    return ok({"post": _one(request, post)}, "Your post is up.")


@api_view(["POST"])
def post_audience(request, pk):
    post, label = services.set_audience(_mine(request, pk), request.user, request.data.get("audience"))
    if post is None:
        return fail(label)
    return ok({"post": _one(request, post)}, label)


@api_view(["POST"])
def post_like(request, pk):
    on, count = services.toggle_like(_live(request, pk), request.user)
    return ok({"on": on, "count": count})


@api_view(["POST"])
def post_save(request, pk):
    on = services.toggle_save(_live(request, pk), request.user)
    return ok({"on": on}, "Saved. Find it under Saved." if on else "Removed from Saved.")


@api_view(["POST"])
def post_report(request, pk):
    done, message = services.report_post(_live(request, pk), request.user, request.data)
    return ok(message=message) if done else fail(message)


@api_view(["GET"])
def post_file(request, pk):
    """Photos, videos and files of a post, for members who can see it. Videos stream in ranges."""
    item = get_object_or_404(PostMedia, pk=pk)
    if not (Post.visible_to(request.user).filter(pk=item.post_id).exists() or Post.objects.filter(pk=item.post_id, author=request.user).exists()):
        return fail("Not found.", 404)
    return serve_media(request._request, item)


# ─────────────────────────────────────────────────────────────
# COMMENTS
# ─────────────────────────────────────────────────────────────
@api_view(["GET", "POST"])
def comments(request, pk):
    post = _live(request, pk)
    if request.method == "POST":
        comment, error = services.add_comment(request.user, post, request.data)
        if error:
            return fail(error)
        return ok({"comment": serial.comment(request, comment, request.user, post.author_id), "count": post.comment_count}, code=201)
    q = (request.query_params.get("q") or "").strip()[:60]
    top, total = services.comment_tree(request.user, post, q)
    return ok({"comments": [serial.comment(request, c, request.user, post.author_id) for c in top], "total": total, "q": q})


def _comment(request, pk):
    comment = get_object_or_404(Comment.objects.select_related("post", "author__profile"), pk=pk)
    if not Post.visible_to(request.user).filter(pk=comment.post_id, status="published").exists():
        return None
    return comment


@api_view(["POST"])
def comment_like(request, pk):
    comment = _comment(request, pk)
    if comment is None:
        return fail("Not found.", 404)
    on, count = services.toggle_comment_like(comment, request.user)
    return ok({"on": on, "count": count})


@api_view(["DELETE"])
def comment_delete(request, pk):
    comment = get_object_or_404(Comment.objects.select_related("post"), pk=pk)
    if request.user.pk not in (comment.author_id, comment.post.author_id):
        return fail("Not found.", 404)
    return ok({"count": services.delete_comment(comment)}, "Comment deleted.")


@api_view(["POST"])
def comment_share(request, pk):
    comment = _comment(request, pk)
    if comment is None:
        return fail("Not found.", 404)
    to = User.objects.filter(public_id=request.data.get("to") or None, is_active=True, profile__member_id__isnull=False).first() if _uuid(request.data.get("to")) else None
    done, message = services.share_comment(request.user, comment, to, str(request.data.get("note", "")))
    return ok(message=message) if done else fail(message)


@api_view(["GET"])
def comment_private(request, pk):
    """Whether the member can reply in private. Without a connection the app opens the profile to connect first."""
    from messaging.models import can_message

    comment = _comment(request, pk)
    if comment is None or comment.author_id == request.user.pk:
        return fail("Not found.", 404)
    author = comment.author
    if can_message(request.user, author):
        return ok({"allowed": True, "member": serial.person(request, author), "comment": {"id": comment.pk, "text": serial.rich_text(comment.body)["text"][:300]}})
    return ok({"allowed": False, "member": serial.person(request, author)}, f"Connect with {author.first_name} first. You can message them once they accept.")


def _uuid(value):
    import uuid

    try:
        uuid.UUID(str(value))
        return True
    except ValueError:
        return False


@api_view(["GET"])
def reels(request):
    """Posts with a video, eight a page, for the full screen Reels view. ?before= is the cursor the last page gave."""
    from feed.reels import reels_page

    posts, more, cursor = reels_page(request.user, request.query_params.get("before", ""))
    return ok({"reels": [{**serial.post(request, p, request.user), "video": serial.media(request, p.video)} for p in posts],
               "has_more": more, "before": cursor})
