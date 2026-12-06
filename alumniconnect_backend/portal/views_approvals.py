"""
Class representatives approve classmates who joined; waiting members can
ask their representatives again.
"""
from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from profiles.approval import approve, ask_reps, waiting_for
from profiles.models import Profile


def approvals(request):
    rep = request.user.profile
    if not rep.is_rep:
        raise Http404()
    page = Paginator(waiting_for(rep), 20).get_page(request.GET.get("page"))
    return render(request, "portal_approvals.html", {"page": page, "items": page.object_list, "nav_key": "network"})


@require_POST
def approval_give(request, public_id):
    profile = get_object_or_404(Profile, user__public_id=public_id, user__is_active=True)
    error = approve(request.user, profile, request)
    if request.headers.get("x-requested-with") == "fetch":
        return JsonResponse({"ok": not error, "error": error, "message": "" if error else f"{profile.user.first_name} is approved."}, status=400 if error else 200)
    (messages.error if error else messages.success)(request, error or f"{profile.user.first_name} is approved.")
    return redirect("portal:approvals")


@require_POST
def approval_ask(request):
    error = ask_reps(request.user.profile)
    if request.headers.get("x-requested-with") == "fetch":
        return JsonResponse({"ok": not error, "error": error, "message": "" if error else "We reminded your class representatives."}, status=400 if error else 200)
    (messages.error if error else messages.success)(request, error or "We reminded your class representatives.")
    return redirect("portal:home")
