import time

from django.conf import settings
from django.contrib.auth import logout
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

from audit.models import StaffSession
from audit.utils import client_ip
from siteconfig.models import SecuritySettings

PUBLIC_STAFF_PATHS = ("login/", "code/", "logout/", "password/")


class StaffAreaMiddleware:
    """
    Server side wall around /management/. Every request is checked here,
    so a copied link never opens a page for someone who is not signed in as staff.
    Members who are signed in get a plain not found page.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.prefix = f"/{settings.MANAGEMENT_PATH}/"

    def __call__(self, request):
        path = request.path
        if path.startswith(self.prefix):
            if settings.MANAGEMENT_IPS and client_ip(request) not in settings.MANAGEMENT_IPS:
                raise Http404()
            rest = path[len(self.prefix):]
            if not rest.startswith(PUBLIC_STAFF_PATHS):
                response = self.check(request)
                if response is not None:
                    return response
        return self.get_response(request)

    def check(self, request):
        user = request.user
        if not user.is_authenticated:
            return redirect(f"{reverse('dashboard:login')}?next={request.path}")
        if not user.is_staff or not user.is_active:
            raise Http404()
        key = request.session.session_key
        record = StaffSession.objects.filter(session_key=key, user=user).first() if key else None
        security = SecuritySettings.load()
        now = time.time()
        last = request.session.get("staff_seen", now)
        if record is None or now - last > security.idle_minutes * 60:
            if record:
                record.delete()
            logout(request)
            return redirect(f"{reverse('dashboard:login')}?next={request.path}")
        request.session["staff_seen"] = now
        if (timezone.now() - record.last_seen).total_seconds() > 60:
            StaffSession.objects.filter(pk=record.pk).update(last_seen=timezone.now())
        return None
