"""
Folders for saved posts and jobs, like Instagram collections. A member
names their own folders; a saved item sits in one folder or in none.
Used by the portal and the apps.
"""
import uuid

from django.db import IntegrityError
from django.db.models import Count

from jobs.models import SavedJob

from .models import SaveFolder, SavedPost


def folders_of(user):
    return SaveFolder.objects.filter(user=user).annotate(post_count=Count("posts", distinct=True), job_count=Count("jobs", distinct=True))


def _clean(name):
    return " ".join((name or "").split())[:40]


def create_folder(user, name):
    """Returns (folder, error)."""
    name = _clean(name)
    if not name:
        return None, "Give the folder a name."
    if SaveFolder.objects.filter(user=user).count() >= SaveFolder.MAX:
        return None, f"You can have up to {SaveFolder.MAX} folders."
    if SaveFolder.objects.filter(user=user, name__iexact=name).exists():
        return None, "You already have a folder with that name."
    try:
        return SaveFolder.objects.create(user=user, name=name), ""
    except IntegrityError:
        return None, "You already have a folder with that name."


def rename_folder(folder, name):
    name = _clean(name)
    if not name:
        return "Give the folder a name."
    if SaveFolder.objects.filter(user=folder.user, name__iexact=name).exclude(pk=folder.pk).exists():
        return "You already have a folder with that name."
    folder.name = name
    folder.save(update_fields=["name"])
    return ""


def own_folder(user, folder_id):
    """The member's folder with this id, or None. Ids from other members find nothing."""
    if not str(folder_id or "").isdigit():
        return None
    return SaveFolder.objects.filter(user=user, pk=int(folder_id)).first()


def move(user, kind, item_id, folder_id):
    """Puts a saved post or job into a folder, or into none. Returns an error or ""."""
    folder = own_folder(user, folder_id) if folder_id not in (None, "", "none") else None
    if folder_id not in (None, "", "none") and folder is None:
        return "That folder was not found."
    if kind == "post":
        try:
            item_id = uuid.UUID(str(item_id))
        except ValueError:
            return "Save it first, then choose a folder."
    elif not str(item_id).isdigit():
        return "Save it first, then choose a folder."
    model, field = (SavedPost, "post_id") if kind == "post" else (SavedJob, "job_id")
    changed = model.objects.filter(user=user, **{field: item_id}).update(folder=folder)
    return "" if changed else "Save it first, then choose a folder."


def in_folder(qs, user, folder):
    """Saved posts or jobs, all of them, the ones in no folder ("none") or one folder."""
    if folder == "none":
        return qs.filter(saves__user=user, saves__folder__isnull=True)
    found = own_folder(user, folder)
    if found:
        return qs.filter(saves__user=user, saves__folder=found)
    return qs.filter(saves__user=user)
