from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from messaging.models import unread_count

from .grouping import group_notes
from .models import Notification


def note_list(request):
    page = Paginator(Notification.objects.filter(user=request.user).select_related("actor__profile"), 20).get_page(request.GET.get("page"))
    notes = list(page.object_list)
    unread = [n.pk for n in notes if n.read_at is None]
    for n in notes:
        n.fresh = n.pk in unread
    if unread:
        Notification.objects.filter(pk__in=unread).update(read_at=timezone.now())
    return render(request, "notifications.html", {"notes": group_notes(notes), "page": page, "nav_key": "notes"})


@require_POST
def remove_note(request, pk):
    also = [int(i) for i in request.POST.getlist("also") if str(i).isdigit()][:50]
    Notification.objects.filter(user=request.user, pk__in=[pk, *also]).delete()
    if request.headers.get("X-Requested-With") == "fetch":
        return JsonResponse({"ok": True})
    return redirect(request.POST.get("next") if str(request.POST.get("next", "")).startswith("/portal/") else "notifications:list")


@require_POST
def clear_notes(request):
    Notification.objects.filter(user=request.user).delete()
    return redirect("notifications:list")


@require_POST
def open_note(request, pk):
    note = Notification.objects.filter(user=request.user, pk=pk).first()
    if note and note.read_at is None:
        note.read_at = timezone.now()
        note.save(update_fields=["read_at"])
    link = note.link if note and note.link.startswith("/portal/") else "/portal/home/"
    return redirect(link)


@require_GET
def poll(request):
    """Counts for the menu badges and any new notes to show as pop ups, checked every half minute."""
    try:
        after = int(request.GET.get("after", 0))
    except ValueError:
        after = 0
    qs = Notification.objects.filter(user=request.user)
    fresh = []
    if after:
        fresh = [{"id": n.pk, "text": n.text, "link": n.link} for n in qs.filter(pk__gt=after, read_at__isnull=True).order_by("pk")[:3]]
    last = qs.order_by("-pk").values_list("pk", flat=True).first() or 0
    return JsonResponse({"notes": qs.filter(read_at__isnull=True).count(), "messages": unread_count(request.user), "last": last, "fresh": fresh})
