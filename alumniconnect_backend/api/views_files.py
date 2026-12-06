from datetime import timedelta
from urllib.parse import urlsplit

from django.http import Http404, QueryDict
from django.urls import Resolver404, resolve, reverse
from django.utils import timezone
from rest_framework.decorators import api_view

from .base import fail, ok
from .models import DownloadTicket

TICKET_SECONDS = 5 * 60

# Branded PDF, Excel and calendar files the app may open in the browser.
# Each one still checks that the member may see it, exactly as on the web.
ALLOWED = {
    "portal:my_card", "portal:event_ics", "portal:ticket_qr", "portal:job_cv", "messaging:file",
    "hiring:export", "hiring:session", "hiring:test",
    "mentorship:mentees_export", "mentorship:programme",
    "eventdesk:summary_export", "eventdesk:people_export", "eventdesk:payments_export",
}
EXPORT_PARAM = {"hiring:session", "hiring:test", "mentorship:programme"}


def _match(path):
    parts = urlsplit(path)
    if parts.scheme or parts.netloc or not parts.path.startswith("/portal/"):
        return None, None
    try:
        match = resolve(parts.path)
    except Resolver404:
        return None, None
    name = f"{match.namespace}:{match.url_name}" if match.namespace else match.url_name
    if name not in ALLOWED:
        return None, None
    query = QueryDict(parts.query)
    if name in EXPORT_PARAM and query.get("export") not in ("pdf", "excel"):
        return None, None
    return match, query


@api_view(["POST"])
def ticket(request):
    """A five minute, single use link to one file. The app opens it in the browser, never inside the app."""
    path = str(request.data.get("path", ""))[:300]
    match, _ = _match(path)
    if match is None:
        return fail("That file cannot be downloaded.", 404)
    item = DownloadTicket.objects.create(user=request.user, path=path)
    DownloadTicket.objects.filter(user=request.user, created_at__lt=timezone.now() - timedelta(days=1)).delete()
    return ok({"url": request.build_absolute_uri(reverse("api:download", args=[item.pk])), "expires_in": TICKET_SECONDS})


def download(request, pk):
    item = DownloadTicket.objects.select_related("user__profile").filter(pk=pk, used_at__isnull=True,
                                                                         created_at__gte=timezone.now() - timedelta(seconds=TICKET_SECONDS)).first()
    if item is None or not item.user.is_active:
        raise Http404()
    claimed = DownloadTicket.objects.filter(pk=pk, used_at__isnull=True).update(used_at=timezone.now())
    if not claimed:
        raise Http404()
    match, query = _match(item.path)
    if match is None:
        raise Http404()
    request.user = item.user
    request.GET = query
    return match.func(request, *match.args, **match.kwargs)
