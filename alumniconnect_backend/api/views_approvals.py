"""Membership approvals for the apps: representatives approve, waiting members ask again."""
from rest_framework.decorators import api_view

from profiles.approval import approve, ask_reps, waiting_for
from profiles.models import Profile

from . import serial
from .base import fail, ok, page_of


@api_view(["GET"])
def approvals(request):
    """Members of the representative's batches who wait for approval, 20 a page."""
    rep = request.user.profile
    if not rep.is_rep:
        return ok({"members": [], "has_more": False, "page": 1, "total": 0})
    page, meta = page_of(request, waiting_for(rep), 20)
    return ok({"members": [{**serial.person(request, p.user), "joined": p.created_at.isoformat()} for p in page.object_list], **meta})


@api_view(["POST"])
def approval_give(request, public_id):
    profile = Profile.objects.filter(user__public_id=public_id, user__is_active=True).first()
    if profile is None:
        return fail("Not found.", 404)
    error = approve(request.user, profile, request)
    return fail(error, 403 if error.startswith("Only") else 400) if error else ok(message=f"{profile.user.first_name} is approved.")


@api_view(["POST"])
def approval_ask(request):
    error = ask_reps(request.user.profile)
    return fail(error) if error else ok(message="We reminded your class representatives.")
