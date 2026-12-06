"""
Saved posts and jobs in named folders, like Instagram collections.
"""
from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from feed.folders import create_folder, folders_of, in_folder, move, own_folder, rename_folder
from feed.models import Post, SaveFolder
from feed.views import annotated, decorate

from .views_jobs import _annotated as jobs_annotated
from .views_jobs import viewable_jobs

KINDS = [("posts", "Posts"), ("jobs", "Jobs")]


def _back(request):
    to = request.POST.get("next", "")
    return redirect(to if to.startswith("/portal/saved/") else reverse("portal:saved"))


def saved(request):
    user = request.user
    kind = request.GET.get("kind", "posts")
    kind = kind if kind in dict(KINDS) else "posts"
    folder = request.GET.get("folder", "")
    current = own_folder(user, folder)
    folder = "none" if folder == "none" else (str(current.pk) if current else "")
    if kind == "posts":
        qs = in_folder(Post.visible_to(user).filter(status="published"), user, folder).order_by("-saves__created_at")
        page = Paginator(annotated(user, qs).distinct(), 10).get_page(request.GET.get("page"))
        items = decorate(list(page.object_list), user)
    else:
        qs = in_folder(viewable_jobs(user), user, folder).order_by("-created_at", "-pk")
        page = Paginator(jobs_annotated(qs, user), 20).get_page(request.GET.get("page"))
        items = list(page.object_list)
    keep = "&".join(x for x in [f"kind={kind}", f"folder={folder}" if folder else ""] if x)
    return render(request, "portal_saved.html", {"kind": kind, "kinds": KINDS, "folder": folder, "current": current, "folders": folders_of(user),
                                                 "items": items, "posts": items if kind == "posts" else [], "page": page, "keep": keep,
                                                 "here": f"{reverse('portal:saved')}?{keep}", "nav_key": "home"})


@require_POST
def folder_new(request):
    folder, error = create_folder(request.user, request.POST.get("name"))
    if error:
        messages.error(request, error)
        return _back(request)
    messages.success(request, f"Folder {folder.name} is ready.")
    return redirect(f"{reverse('portal:saved')}?kind={request.POST.get('kind', 'posts')}&folder={folder.pk}")


@require_POST
def folder_edit(request, pk):
    folder = get_object_or_404(SaveFolder, pk=pk, user=request.user)
    if request.POST.get("action") == "delete":
        folder.delete()
        messages.success(request, "Folder deleted. What was in it is still saved.")
        return redirect(reverse("portal:saved"))
    error = rename_folder(folder, request.POST.get("name"))
    (messages.error if error else messages.success)(request, error or "Folder renamed.")
    return _back(request)


@require_POST
def saved_move(request):
    kind = "job" if request.POST.get("kind") == "job" else "post"
    error = move(request.user, kind, request.POST.get("item", ""), request.POST.get("folder"))
    (messages.error if error else messages.success)(request, error or "Moved.")
    return _back(request)
