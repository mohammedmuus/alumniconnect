from io import StringIO

from django.conf import settings
from django.core.management import call_command
from django.http import Http404, HttpResponse
from django.utils.crypto import constant_time_compare
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from alumniconnect.ratelimit import over_limit
from audit.utils import client_ip


# ─────────────────────────────────────────────────────────────
# NOTES AFTER EVENTS FROM AN OUTSIDE SCHEDULER
# Opened once a day. Each person gets the note once, so extra calls send nothing.
# ─────────────────────────────────────────────────────────────
@never_cache
@require_GET
def event_followups(request, key):
    expected = settings.TASK_KEY
    if over_limit(f"task:{client_ip(request)}", 20, 3600) or len(expected) < 32 or not constant_time_compare(key, expected):
        raise Http404
    out = StringIO()
    call_command("send_event_followups", stdout=out)
    response = HttpResponse(out.getvalue().strip(), content_type="text/plain; charset=utf-8")
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response
