from datetime import timedelta
from io import StringIO

from django.conf import settings
from django.core.management import call_command
from django.http import Http404, HttpResponse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from alumniconnect.ratelimit import over_limit
from audit.utils import client_ip

from .models import Pledge

EVERY = timedelta(hours=60)


# ─────────────────────────────────────────────────────────────
# PLEDGE REMINDERS FROM AN OUTSIDE SCHEDULER
# Hosting without scheduled tasks opens this secret link every three days
# instead. A wrong key looks like a missing page, and a second call within
# three days sends nothing.
# ─────────────────────────────────────────────────────────────
@never_cache
@require_GET
def pledge_reminders(request, key):
    expected = settings.TASK_KEY
    if over_limit(f"task:{client_ip(request)}", 20, 3600) or len(expected) < 32 or not constant_time_compare(key, expected):
        raise Http404
    if Pledge.objects.filter(reminded_at__gte=timezone.now() - EVERY).exists():
        text = "Skipped. Reminders went out less than three days ago."
    else:
        out = StringIO()
        call_command("send_pledge_reminders", stdout=out)
        text = out.getvalue().strip()
    response = HttpResponse(text, content_type="text/plain; charset=utf-8")
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response
