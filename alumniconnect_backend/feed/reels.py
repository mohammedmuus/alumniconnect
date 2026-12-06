"""
Reels: posts with a video, one full screen at a time. Newest first, with
videos on topics the member likes moved up within each page and topics
they asked to see fewer of left out.
"""
from django.utils.dateparse import parse_datetime

from tastes import services as tastes

from .models import Post
from .views import annotated, decorate

REEL_PAGE = 8


def reels_page(user, before=""):
    """(posts, has_more, cursor). Each post has .video, its first video."""
    qs = Post.visible_to(user).filter(status="published", media__kind="video").exclude(pk__in=tastes.hidden_ids(user)).distinct()
    when = parse_datetime(before) if before else None
    if when:
        qs = qs.filter(published_at__lt=when)
    posts = list(annotated(user, qs.order_by("-published_at"))[:REEL_PAGE + 1])
    more = len(posts) > REEL_PAGE
    posts = posts[:REEL_PAGE]
    cursor = posts[-1].published_at.isoformat() if posts and more else ""
    score_map = tastes.scores(user)
    kept = [p for p in posts if p.author_id == user.pk or not tastes.disliked(tastes.text_of_post(p), score_map)]
    picked = tastes.chosen(user)
    kept.sort(key=lambda p: -tastes.taste_of(tastes.text_of_post(p), picked, score_map))
    for p in kept:
        p.video = next((m for m in p.media.all() if m.kind == "video"), None)
    return decorate([p for p in kept if p.video], user), more, cursor


def reels_view(request):
    """The full screen video page. ?before loads the next few as HTML for the page to add."""
    from django.http import JsonResponse
    from django.shortcuts import render
    from django.template.loader import render_to_string

    posts, more, cursor = reels_page(request.user, request.GET.get("before", ""))
    if request.headers.get("X-Requested-With") == "fetch":
        html = render_to_string("reel_items.html", {"posts": posts}, request)
        return JsonResponse({"html": html, "more": more, "before": cursor})
    return render(request, "reels.html", {"posts": posts, "more": more, "before": cursor, "nav_key": "home"})
