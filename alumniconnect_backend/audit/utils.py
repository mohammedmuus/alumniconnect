import re

from .models import AuditLog

_BROWSERS = [("Edg/", "Edge"), ("OPR/", "Opera"), ("Chrome/", "Chrome"), ("Firefox/", "Firefox"), ("Safari/", "Safari")]
_SYSTEMS = [("Windows", "Windows"), ("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Mac OS X", "Mac"), ("Linux", "Linux")]


def client_ip(request):
    """Address of the visitor. Nginx sets X-Real-IP on the server; it is ignored elsewhere."""
    from django.conf import settings

    if settings.SECURE_PROXY_SSL_HEADER:
        real = request.META.get("HTTP_X_REAL_IP", "").strip()
        if real:
            return real
    return request.META.get("REMOTE_ADDR") or None


def device_label(request):
    agent = request.META.get("HTTP_USER_AGENT", "")
    browser = next((name for key, name in _BROWSERS if key in agent), "Browser")
    system = next((name for key, name in _SYSTEMS if key in agent), "")
    return f"{browser} on {system}" if system else browser


def log(request, action, record, change="", actor=None):
    user = actor if actor is not None else getattr(request, "user", None)
    if user is not None and not getattr(user, "is_authenticated", False):
        user = None
    label = str(user) if user else "System" if request is None else "Visitor"
    AuditLog.objects.create(
        actor=user,
        actor_label=label[:120],
        action=action,
        record=re.sub(r"\s+", " ", str(record))[:200],
        change=re.sub(r"\s+", " ", str(change))[:400],
        ip=client_ip(request) if request else None,
        device=device_label(request)[:120] if request else "Server",
    )
