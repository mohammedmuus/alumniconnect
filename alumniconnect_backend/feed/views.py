import os
import re
import uuid
from datetime import timedelta

from django.contrib import messages
from django.core.cache import cache
from django.db.models import Case, Exists, IntegerField, OuterRef, Q, Value, When
from django.http import FileResponse, Http404, HttpResponse, JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_GET, require_POST

from accounts.models import User
from network.models import Connection
from tastes import services as tastes
from alumniconnect import thumbs

from . import services
from .models import Comment, Like, Post, PostMedia, SavedPost

PAGE = 10
FILTERS = [("all", "All"), ("connections", "Connections"), ("foryou", "For you"), ("class", "My class"), ("jobs", "Jobs"), ("events", "Events"), ("mentoring", "Mentoring"), ("saved", "Saved")]


def _is_fetch(request):
    return request.headers.get("X-Requested-With") == "fetch"


def _reply(request, data, message="", status=200):
    """JSON for the page script, or a normal redirect when the browser posted the form itself."""
    if _is_fetch(request):
        if message:
            data["message"] = message
        return JsonResponse(data, status=status)
    if message:
        (messages.error if status >= 400 else messages.success)(request, message)
    return redirect(request.POST.get("next") if str(request.POST.get("next", "")).startswith("/portal/") else "portal:home")


def _fail(request, message):
    return _reply(request, {"ok": False, "error": message}, message, status=400)


# ─────────────────────────────────────────────────────────────
# READING THE FEED
# ─────────────────────────────────────────────────────────────
def annotated(user, qs):
    return (qs.select_related("author__profile__olevel_school", "author__profile__alevel_school", "job", "event__event_type")
            .prefetch_related("media")
            .annotate(liked=Exists(Like.objects.filter(post=OuterRef("pk"), user=user)),
                      saved=Exists(SavedPost.objects.filter(post=OuterRef("pk"), user=user))))


def decorate(posts, user):
    """Adds the label, the photo and video tiles and the file list each card shows."""
    mine = set(user.profile.classes)
    for post in posts:
        items = list(post.media.all())
        post.visual = [m for m in items if m.kind != "file"]
        post.docs = [m for m in items if m.kind == "file"]
        post.extra = max(0, len(post.visual) - 4)
        if post.status == "draft":
            post.tag = ("Draft", "grey")
        elif post.status == "hidden":
            post.tag = ("Hidden", "grey")
        elif post.audience == "me":
            post.tag = ("Only me", "grey")
        elif post.kind == "job":
            post.tag = ("Job", "teal")
        elif post.kind == "event" and post.event_id:
            post.tag = (post.event.event_type.name if post.event.event_type_id else "Event", "maroon")
        elif post.kind == "question":
            post.tag = ("Question", "brass")
        elif post.audience == "class" and (post.audience_school_id, post.audience_year) in mine:
            post.tag = ("My class", "brass")
        elif post.audience == "school":
            post.tag = ("My school", "brass")
        else:
            post.tag = None
    return posts


def _class_q(user):
    q = Q(pk__in=[])
    for school, year in user.profile.classes:
        q |= Q(author__profile__olevel_school_id=school, author__profile__olevel_year=year)
        q |= Q(author__profile__alevel_school_id=school, author__profile__alevel_year=year)
        q |= Q(audience="class", audience_school_id=school, audience_year=year)
    return q


FOR_YOU_DAYS = 30


def _school_q(user):
    q = Q(pk__in=[])
    for school, _year in user.profile.classes:
        q |= Q(author__profile__olevel_school_id=school) | Q(author__profile__alevel_school_id=school)
    return q


FOR_YOU_POOL = 400


def _for_you_order(user):
    """The member's For you order, worked out once and kept for five minutes so pages stay stable."""
    key = f"foryou:{user.pk}"
    order = cache.get(key)
    if order is not None:
        return order
    since = timezone.now() - timedelta(days=FOR_YOU_DAYS)
    rows = list(Post.visible_to(user).filter(status="published", published_at__gte=since).exclude(author=user)
                .exclude(pk__in=tastes.hidden_ids(user))
                .annotate(mine=Case(When(_class_q(user), then=Value(5)), default=Value(0), output_field=IntegerField()),
                          school=Case(When(_school_q(user), then=Value(2)), default=Value(0), output_field=IntegerField()))
                .select_related("job", "event").order_by("-published_at")[:FOR_YOU_POOL])
    picked, score_map = tastes.chosen(user), tastes.scores(user)
    now = timezone.now()

    def score(post):
        text = tastes.text_of_post(post)
        if tastes.disliked(text, score_map):
            return None
        days = (now - post.published_at).total_seconds() / 86400
        return post.like_count + post.comment_count * 2 + post.mine + post.school + max(0.0, 6 - days / 5) + tastes.taste_of(text, picked, score_map)

    scored = [(score(p), p.pk) for p in rows]
    order = [pk for value, pk in sorted((x for x in scored if x[0] is not None), key=lambda x: x[0], reverse=True)]
    cache.set(key, order, 300)
    return order


def for_you(user, offset=0):
    """Posts picked for the member: popular ones from their schools and class, and ones about what they like to read.
    Paged by position because the order is by score, not by time."""
    order = _for_you_order(user)
    ids = order[offset:offset + PAGE]
    found = {p.pk: p for p in annotated(user, Post.objects.filter(pk__in=ids))}
    posts = [found[pk] for pk in ids if pk in found]
    more = len(order) > offset + PAGE
    return decorate(posts, user), more, f"n{offset + PAGE}" if more else ""


def feed_page(user, filt="all", before=None):
    """One page of posts. before is the cursor the last page gave: a time, or a position for For you."""
    filt = filt if filt in dict(FILTERS) else "all"
    if isinstance(before, str):
        if filt == "foryou":
            return for_you(user, int(before[1:]) if re.fullmatch(r"n\d{1,5}", before) else 0)
        before = parse_datetime(before) if before else None
    elif filt == "foryou":
        return for_you(user)
    qs = Post.visible_to(user).filter(status="published")
    if filt == "connections":
        qs = qs.filter(author_id__in=Connection.connected_ids(user))
    elif filt == "class":
        qs = qs.filter(_class_q(user))
    elif filt == "jobs":
        qs = qs.filter(kind="job")
    elif filt == "events":
        qs = qs.filter(kind="event")
    elif filt == "mentoring":
        # Advice and questions from members who mentor, not their job or event posts.
        qs = qs.filter(author__mentor_offer__is_open=True, kind__in=["post", "question"])
    elif filt == "saved":
        qs = qs.filter(saves__user=user)
    if before:
        qs = qs.filter(published_at__lt=before)
    if filt != "saved":
        qs = qs.exclude(pk__in=tastes.hidden_ids(user))
    posts = list(annotated(user, qs)[: PAGE + 1])
    more = len(posts) > PAGE
    posts = posts[:PAGE]
    cursor = posts[-1].published_at.isoformat() if posts and more else ""
    if filt == "all":
        # Posts only about topics the member keeps asking to see fewer of stay out of their feed.
        score_map = tastes.scores(user)
        posts = [p for p in posts if p.author_id == user.pk or not tastes.disliked(tastes.text_of_post(p), score_map)]
    return decorate(posts, user), more, cursor


def feed_context(request):
    """What the member home page needs for its feed."""
    user = request.user
    filt = request.GET.get("f", "all")
    posts, more, cursor = feed_page(user, filt)
    drafts = decorate(list(annotated(user, Post.objects.filter(author=user, status="draft"))[:5]), user) if filt == "all" else []
    mentors = open_mentors(user) if filt == "mentoring" else []
    return {"posts": posts, "drafts": drafts, "more": more, "cursor": cursor, "filt": filt if filt in dict(FILTERS) else "all", "filters": FILTERS,
            "mentors": mentors}


def open_mentors(user, limit=6):
    """Mentors taking new mentees, shown above the posts when the Mentoring filter is on."""
    from mentoring.models import MentorOffer
    from network.models import Block

    return list(MentorOffer.objects.filter(is_open=True, mentor__is_active=True).exclude(mentor=user).exclude(mentor_id__in=Block.ids(user))
                .select_related("mentor__profile__olevel_school", "mentor__profile__alevel_school").order_by("-updated_at")[:limit])


@require_GET
def more(request):
    posts, more_left, cursor = feed_page(request.user, request.GET.get("f", "all"), request.GET.get("before", "")[:40])
    html = render_to_string("post_list.html", {"posts": posts, "filt": request.GET.get("f", "all")}, request)
    return JsonResponse({"html": html, "more": more_left, "before": cursor})


def detail(request, pk):
    post = get_object_or_404(annotated(request.user, Post.visible_to(request.user)), pk=pk)
    decorate([post], request.user)
    if post.status == "published" and post.author_id != request.user.pk:
        services.seen(request.user, [post.pk], opened=True)
    return render(request, "post_detail.html", {"post": post, "comments": post.comments.select_related("author__profile"), "nav_key": "home"})


# ─────────────────────────────────────────────────────────────
# WRITING
# ─────────────────────────────────────────────────────────────
@require_POST
def create(request):
    user = request.user
    post, error = services.create_post(user, request.POST, request.FILES.getlist("files"))
    if error:
        return _fail(request, error)
    draft = post.status == "draft"
    post = annotated(user, Post.objects.filter(pk=post.pk)).get()
    decorate([post], user)
    html = render_to_string("post_card.html", {"post": post}, request)
    return _reply(request, {"ok": True, "html": html, "draft": draft}, "Your draft is saved." if draft else "Your post is up.")


@require_POST
def publish(request, pk):
    post = get_object_or_404(Post, pk=pk, author=request.user, status="draft")
    services.publish_post(post, request.user)
    post = annotated(request.user, Post.objects.filter(pk=post.pk)).get()
    decorate([post], request.user)
    return _reply(request, {"ok": True, "html": render_to_string("post_card.html", {"post": post}, request)}, "Your post is up.")


@require_POST
def edit(request, pk):
    post = get_object_or_404(Post.objects.exclude(status="hidden"), pk=pk, author=request.user)
    post, error = services.edit_post(post, request.user, request.POST)
    if error:
        return _fail(request, error)
    return _reply(request, {"ok": True, "html": render_to_string("post_body.html", {"post": post}, request)}, "Post updated.")


@require_POST
def audience(request, pk):
    """Changes who sees a post, so a post kept for oneself can be shared later."""
    post = get_object_or_404(Post.objects.exclude(status="hidden"), pk=pk, author=request.user)
    post, label = services.set_audience(post, request.user, request.POST.get("audience"))
    if post is None:
        return _fail(request, label)
    post = annotated(request.user, Post.objects.filter(pk=post.pk)).get()
    decorate([post], request.user)
    return _reply(request, {"ok": True, "html": render_to_string("post_card.html", {"post": post}, request)}, label)


@require_POST
def delete(request, pk):
    post = get_object_or_404(Post, pk=pk, author=request.user)
    post.delete()
    return _reply(request, {"ok": True}, "Post deleted.")


def _live_post(request, pk):
    return get_object_or_404(Post.visible_to(request.user).filter(status="published"), pk=pk)


@require_POST
def like(request, pk):
    on, count = services.toggle_like(_live_post(request, pk), request.user)
    return _reply(request, {"ok": True, "on": on, "count": count})


@require_POST
def fewer(request, pk):
    """See fewer posts like this."""
    tastes.fewer(request.user, _live_post(request, pk))
    cache.delete(f"foryou:{request.user.pk}")
    return _reply(request, {"ok": True}, "You will see fewer posts like this.")


@require_POST
def seen(request):
    """Posts the member stayed on for a few seconds, sent in small batches by the page."""
    ids = []
    for raw in request.POST.getlist("ids")[:30]:
        try:
            ids.append(uuid.UUID(raw))
        except ValueError:
            continue
    services.seen(request.user, ids)
    return JsonResponse({"ok": True})


@require_POST
def save(request, pk):
    created = services.toggle_save(_live_post(request, pk), request.user)
    return _reply(request, {"ok": True, "on": created}, "Saved. Find it under Saved." if created else "Removed from Saved.")


def comments(request, pk):
    post = _live_post(request, pk)
    if request.method == "POST":
        return _add_comment(request, post)
    q = (request.GET.get("q") or "").strip()[:60]
    top, total = services.comment_tree(request.user, post, q)
    return HttpResponse(render_to_string("comment_list.html", {"comments": top, "post": post, "q": q, "total": total}, request))


def _add_comment(request, post):
    comment, error = services.add_comment(request.user, post, request.POST)
    if error:
        return _fail(request, error)
    html = render_to_string("comment.html", {"c": comment, "post": post}, request)
    return _reply(request, {"ok": True, "html": html, "count": post.comment_count, "parent": comment.parent_id, "id": comment.pk})


def _comment(request, pk):
    comment = get_object_or_404(Comment.objects.select_related("post", "author__profile"), pk=pk)
    if not Post.visible_to(request.user).filter(pk=comment.post_id, status="published").exists():
        raise Http404()
    return comment


@require_POST
def comment_like(request, pk):
    on, count = services.toggle_comment_like(_comment(request, pk), request.user)
    return _reply(request, {"ok": True, "on": on, "count": count})


@require_POST
def comment_delete(request, pk):
    comment = get_object_or_404(Comment.objects.select_related("post"), pk=pk)
    if request.user.pk not in (comment.author_id, comment.post.author_id):
        raise Http404()
    count = services.delete_comment(comment)
    return _reply(request, {"ok": True, "count": count}, "Comment deleted.")


@require_POST
def comment_share(request, pk):
    """Sends one comment to a member's inbox, with a short note."""
    comment = _comment(request, pk)
    raw = request.POST.get("to", "")
    to = User.objects.filter(public_id=raw, is_active=True, profile__member_id__isnull=False).first() if _uuid(raw) else None
    done, message = services.share_comment(request.user, comment, to, request.POST.get("note", ""))
    return _reply(request, {"ok": True}, message) if done else _fail(request, message)


def comment_dm(request, pk):
    """Reply to a comment in private. Without a connection, the member is asked to connect first."""
    from messaging.models import can_message

    comment = _comment(request, pk)
    author = comment.author
    if author.pk == request.user.pk:
        raise Http404()
    if can_message(request.user, author):
        return redirect(f"{reverse('messaging:thread', args=[author.public_id])}?comment={comment.pk}")
    messages.info(request, f"Connect with {author.first_name} first. You can message them once they accept.")
    return redirect("portal:member", public_id=author.public_id)


def _uuid(value):
    
    try:
        uuid.UUID(str(value))
        return True
    except ValueError:
        return False


@require_GET
def people(request):
    """Members to mention: connections first, then everyone else, matched by name."""

    q = (request.GET.get("q") or "").strip()[:40]
    from network.models import Block

    qs = (User.objects.filter(is_active=True, profile__member_id__isnull=False).exclude(pk=request.user.pk).exclude(pk__in=Block.ids(request.user))
          .select_related("profile__olevel_school"))
    for word in q.split()[:3]:
        qs = qs.filter(Q(first_name__icontains=word) | Q(last_name__icontains=word))
    if request.GET.get("for") == "message":
        qs = qs.filter(pk__in=Connection.connected_ids(request.user))
    mine = Connection.connected_ids(request.user)
    found = sorted(qs[:40], key=lambda u: (u.pk not in mine, u.first_name.lower(), u.last_name.lower()))[:8]
    return JsonResponse({"people": [{"id": str(u.public_id), "name": u.get_full_name(), "line": u.profile.class_label or "",
                                     "photo": u.profile.photo.url if u.profile.photo else "", "initials": u.initials} for u in found]})


@require_POST
def report(request, pk):
    post = _live_post(request, pk)
    if post.author_id == request.user.pk:
        raise Http404()
    done, message = services.report_post(post, request.user, request.POST)
    return _reply(request, {"ok": True}, message) if done else _fail(request, message)


# ─────────────────────────────────────────────────────────────
# FILES
# Photos, videos and files are read through this view so only
# members who can see the post can open them. Videos are served in
# ranges so they can be skipped through.
# ─────────────────────────────────────────────────────────────
RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")


def _chunks(fh, length, block=64 * 1024):
    try:
        while length > 0:
            data = fh.read(min(block, length))
            if not data:
                break
            length -= len(data)
            yield data
    finally:
        fh.close()


@require_GET
def media(request, pk):
    item = get_object_or_404(PostMedia, pk=pk)
    if not Post.visible_to(request.user).filter(pk=item.post_id).exists():
        raise Http404()
    return serve_media(request, item)


def serve_media(request, item):
    width = thumbs.size_for(request.GET.get("size"))
    if width and item.kind == "image":
        name = thumbs.thumbnail(item.file, width)
        if name != item.file.name:
            response = FileResponse(item.file.storage.open(name, "rb"), content_type="image/jpeg")
            response["Cache-Control"] = "private, max-age=604800"
            return response
    try:
        path = item.file.path
        size = os.path.getsize(path)
    except (FileNotFoundError, NotImplementedError):
        raise Http404()
    match = RANGE.match(request.headers.get("Range", ""))
    if match and (match.group(1) or match.group(2)):
        first, last = match.groups()
        if first:
            start, end = int(first), min(int(last) if last else size - 1, size - 1)
        else:
            start, end = max(0, size - int(last)), size - 1
        if start > end or start >= size:
            response = HttpResponse(status=416)
            response["Content-Range"] = f"bytes */{size}"
            return response
        fh = open(path, "rb")
        fh.seek(start)
        response = StreamingHttpResponse(_chunks(fh, end - start + 1), status=206, content_type=item.content_type)
        response["Content-Range"] = f"bytes {start}-{end}/{size}"
        response["Content-Length"] = str(end - start + 1)
    else:
        response = FileResponse(open(path, "rb"), content_type=item.content_type)
        response["Content-Length"] = str(size)
    response["Accept-Ranges"] = "bytes"
    response["Cache-Control"] = "private, max-age=86400"
    response.private_cache = True
    disposition = "attachment" if item.kind == "file" or request.GET.get("download") else "inline"
    response["Content-Disposition"] = f'{disposition}; filename="{item.name}"'
    return response
