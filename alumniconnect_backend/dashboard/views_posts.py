from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from audit.utils import log
from feed.models import Post, PostMedia
from feed.views import serve_media
from notifications.models import notify

from .access import paginate, staff_can

TABS = [("reported", "Reported"), ("hidden", "Hidden"), ("all", "All posts")]


# ─────────────────────────────────────────────────────────────
# MEMBER POSTS
# Staff see what members reported, hide posts that break the rules
# and put them back when a report was wrong.
# ─────────────────────────────────────────────────────────────
@staff_can("content")
def posts(request):
    tab = request.GET.get("tab", "reported")
    tab = tab if tab in dict(TABS) else "reported"
    qs = Post.objects.exclude(status="draft").select_related("author").annotate(
        open_reports=Count("reports", filter=Q(reports__resolved_at__isnull=True), distinct=True))
    if tab == "reported":
        qs = qs.filter(open_reports__gt=0).order_by("-open_reports", "-published_at")
    elif tab == "hidden":
        qs = qs.filter(status="hidden")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(body__icontains=q) | Q(author__first_name__icontains=q) | Q(author__last_name__icontains=q) | Q(author__email__icontains=q))
    counts = {"reported": Post.objects.filter(reports__resolved_at__isnull=True).distinct().count(), "hidden": Post.objects.filter(status="hidden").count(),
              "all": Post.objects.exclude(status="draft").count()}
    tabs = [(k, label, counts[k]) for k, label in TABS]
    return render(request, "posts.html", {"page": paginate(request, qs, 25), "tab": tab, "tabs": tabs})


@staff_can("content")
def post_view(request, pk):
    post = get_object_or_404(Post.objects.select_related("author__profile"), pk=pk)
    reports = post.reports.select_related("reporter").order_by("resolved_at", "-created_at")
    return render(request, "post_review.html", {"post": post, "reports": reports, "media": post.media.all()})


@staff_can("content", "change")
@require_POST
def post_action(request, pk, action):
    post = get_object_or_404(Post.objects.select_related("author"), pk=pk)
    now = timezone.now()
    if action == "hide":
        reason = (request.POST.get("reason") or "").strip()[:200] or "It does not follow the community rules."
        post.status, post.hidden_reason = "hidden", reason
        post.save(update_fields=["status", "hidden_reason"])
        post.reports.filter(resolved_at__isnull=True).update(resolved_at=now)
        notify(post.author, "post", f"One of your posts was hidden. {reason}", reverse("feed:detail", args=[post.pk]),
               email_subject="One of your posts was hidden", email_lines=["One of your posts on Alumni Connect was hidden.", reason])
        log(request, "changed", f"Member post by {post.author}", f"Hidden: {reason}")
        messages.success(request, "Post hidden. The member is told why.")
    elif action == "restore":
        post.status, post.hidden_reason = "published", ""
        post.save(update_fields=["status", "hidden_reason"])
        log(request, "changed", f"Member post by {post.author}", "Shown again")
        messages.success(request, "Post is showing again.")
    elif action == "keep":
        post.reports.filter(resolved_at__isnull=True).update(resolved_at=now)
        log(request, "changed", f"Member post by {post.author}", "Reports closed, post kept")
        messages.success(request, "Reports closed. The post stays up.")
    elif action == "delete":
        author = str(post.author)
        post.delete()
        log(request, "deleted", f"Member post by {author}")
        messages.success(request, "Post deleted.")
        return redirect("dashboard:posts")
    return redirect("dashboard:post_view", pk=pk)


@staff_can("content")
def post_file(request, pk):
    return serve_media(request, get_object_or_404(PostMedia, pk=pk))
