from django.contrib import messages
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import TestInvite
from .services import ensure_answers, finish_test as _finish, save_answers, start_test


def my_tests(request):
    return redirect("scheduling:mine")


def _invite(request, pk):
    return get_object_or_404(TestInvite.objects.select_related("test__owner", "test__job"), pk=pk, user=request.user)


def take(request, pk):
    invite = _invite(request, pk)
    test = invite.test
    if invite.status == "started" and invite.time_left() <= 0:
        _finish(invite)
    if invite.status == "invited":
        return render(request, "test_start.html", {"invite": invite, "test": test, "count": test.questions.count(), "nav_key": "invites"})
    if invite.status == "submitted":
        return render(request, "test_done.html", {"invite": invite, "test": test, "nav_key": "invites"})
    ensure_answers(invite)
    answers = {a.question_id: a for a in invite.answers.all()}
    items = [(q, answers.get(q.pk)) for q in test.questions.all()]
    return render(request, "test_take.html", {"invite": invite, "test": test, "items": items, "seconds": invite.time_left(), "nav_key": "invites"})


@require_POST
def start(request, pk):
    invite = _invite(request, pk)
    if invite.test.is_closed:
        messages.error(request, "This test is closed.")
    else:
        start_test(invite)
    return redirect("assessments:take", pk=pk)


@require_POST
def save(request, pk):
    """Saves the answers. The last save after time runs out still counts for a few seconds, then the test closes."""
    invite = _invite(request, pk)
    if invite.status != "started":
        raise Http404()
    late = save_answers(invite, request.POST)
    if request.POST.get("finish") or late or invite.time_left() <= 0:
        _finish(invite)
        messages.success(request, "Your answers are sent.")
    elif request.headers.get("X-Requested-With") == "fetch":
        return JsonResponse({"ok": True})
    else:
        messages.success(request, "Answers saved.")
    return redirect("assessments:take", pk=pk)


