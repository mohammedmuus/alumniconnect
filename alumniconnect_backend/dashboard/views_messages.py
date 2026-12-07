from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from audit.utils import log
from siteconfig.models import ContactMessage

from .access import paginate, staff_can

TABS = [("new", "New"), ("handled", "Answered"), ("all", "All")]


# ─────────────────────────────────────────────────────────────
# MESSAGES FROM THE WEBSITE CONTACT FORM
# ─────────────────────────────────────────────────────────────
@staff_can("content")
def inbox(request):
    tab = request.GET.get("tab", "new")
    tab = tab if tab in dict(TABS) else "new"
    qs = ContactMessage.objects.select_related("handled_by")
    if tab == "new":
        qs = qs.filter(handled_at__isnull=True)
    elif tab == "handled":
        qs = qs.filter(handled_at__isnull=False)
    q = request.GET.get("q", "").strip()[:80]
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(email__icontains=q) | Q(phone__icontains=q) | Q(subject__icontains=q) | Q(message__icontains=q))
    counts = {"new": ContactMessage.objects.filter(handled_at__isnull=True).count(), "handled": ContactMessage.objects.filter(handled_at__isnull=False).count(),
              "all": ContactMessage.objects.count()}
    tabs = [(k, label, counts[k]) for k, label in TABS]
    return render(request, "inbox.html", {"page": paginate(request, qs, 20), "tab": tab, "tabs": tabs})


@require_POST
@staff_can("content", "change")
def inbox_action(request, pk):
    m = get_object_or_404(ContactMessage, pk=pk)
    if request.POST.get("action") == "reopen":
        m.handled_at, m.handled_by = None, None
        m.save(update_fields=["handled_at", "handled_by"])
        log(request, "changed", f"Contact message {m.pk}", "Marked as new")
        messages.success(request, "Moved back to new.")
    else:
        m.handled_at, m.handled_by = timezone.now(), request.user
        m.save(update_fields=["handled_at", "handled_by"])
        log(request, "changed", f"Contact message {m.pk}", "Marked as answered")
        messages.success(request, "Marked as answered.")
    tab = request.POST.get("tab", "new")
    return redirect(reverse("dashboard:inbox") + f"?tab={tab if tab in dict(TABS) else 'new'}")
