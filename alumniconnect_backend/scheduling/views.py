from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from alumniconnect.queries import keep, match_words


from .models import Invite
from .services import respond_invite


def my_invites(request):
    from assessments.models import TestInvite

    q = request.GET.get("q", "").strip()[:80]
    invites = Paginator(search_invites(Invite.objects.filter(user=request.user), q).select_related("session__owner", "session__job", "slot")
                        .order_by("-created_at", "-pk"), 15).get_page(request.GET.get("ipage"))
    tests = Paginator(search_tests(TestInvite.objects.filter(user=request.user), q).select_related("test__owner", "test__job")
                      .order_by("-created_at", "-pk"), 15).get_page(request.GET.get("tpage"))
    return render(request, "my_invites.html", {"invites": invites, "tests": tests, "q": q, "keep": keep(q=q), "nav_key": "invites"})


def search_invites(qs, q):
    return match_words(qs, q, "session__title", "session__owner__first_name", "session__owner__last_name", "session__job__title")


def search_tests(qs, q):
    return match_words(qs, q, "test__title", "test__owner__first_name", "test__owner__last_name", "test__job__title")


def invite_view(request, pk):
    invite = get_object_or_404(Invite.objects.select_related("session__owner", "session__job", "slot"), pk=pk, user=request.user)
    slots = invite.session.slots_with_counts().filter(starts_at__gte=timezone.now())
    return render(request, "invite.html", {"invite": invite, "session": invite.session, "slots": slots, "nav_key": "invites"})


@require_POST
def respond(request, pk):
    invite = get_object_or_404(Invite.objects.select_related("session__owner"), pk=pk, user=request.user)
    session = invite.session
    if session.cancelled_at or invite.status == "cancelled":
        messages.error(request, "This invitation is cancelled.")
        return redirect("scheduling:invite", pk=pk)
    done, message = respond_invite(invite, request.user, request.POST.get("answer"), request.POST.get("slot"))
    (messages.success if done else messages.error)(request, message)
    return redirect("scheduling:invite", pk=pk)


