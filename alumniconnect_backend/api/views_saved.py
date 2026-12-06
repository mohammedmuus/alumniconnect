"""Saved posts and jobs in named folders, for the apps."""
from rest_framework.decorators import api_view

from feed.folders import create_folder, folders_of, in_folder, move, own_folder, rename_folder
from feed.models import Post, SaveFolder
from feed.views import annotated, decorate
from portal.views_jobs import _annotated as jobs_annotated
from portal.views_jobs import viewable_jobs

from . import serial
from .base import fail, ok, page_of


def _folder(f):
    return {"id": f.pk, "name": f.name, "posts": f.post_count, "jobs": f.job_count}


@api_view(["GET", "POST"])
def folders(request):
    """GET lists your folders with how much is in each. POST {"name"} makes one."""
    if request.method == "POST":
        folder, error = create_folder(request.user, request.data.get("name"))
        if error:
            return fail(error)
        return ok({"folder": _folder(folders_of(request.user).get(pk=folder.pk))}, f"Folder {folder.name} is ready.", code=201)
    return ok({"folders": [_folder(f) for f in folders_of(request.user)], "max": SaveFolder.MAX})


@api_view(["POST", "DELETE"])
def folder(request, pk):
    """POST {"name"} renames the folder. DELETE removes it; what was in it stays saved."""
    found = own_folder(request.user, pk)
    if found is None:
        return fail("Not found.", 404)
    if request.method == "DELETE":
        found.delete()
        return ok(message="Folder deleted. What was in it is still saved.")
    error = rename_folder(found, request.data.get("name"))
    return fail(error) if error else ok({"folder": _folder(folders_of(request.user).get(pk=found.pk))}, "Folder renamed.")


@api_view(["POST"])
def saved_move(request):
    """{"kind": "post" | "job", "id": ..., "folder": folder id or null for none}."""
    kind = "job" if request.data.get("kind") == "job" else "post"
    error = move(request.user, kind, request.data.get("id", ""), request.data.get("folder") or "none")
    return fail(error) if error else ok(message="Moved.")


@api_view(["GET"])
def saved(request):
    """?kind=posts|jobs and ?folder=id, or none for the ones in no folder. Ten posts or twenty jobs a page."""
    user = request.user
    kind = request.query_params.get("kind", "posts")
    folder = request.query_params.get("folder", "")
    if kind == "jobs":
        qs = in_folder(viewable_jobs(user), user, folder).order_by("-created_at", "-pk")
        page, meta = page_of(request, jobs_annotated(qs, user), 20)
        return ok({"jobs": [serial.job(request, j, user) for j in page.object_list], **meta})
    qs = in_folder(Post.visible_to(user).filter(status="published"), user, folder).order_by("-saves__created_at")
    page, meta = page_of(request, annotated(user, qs).distinct(), 10)
    return ok({"posts": [serial.post(request, p, user) for p in decorate(list(page.object_list), user)], **meta})
