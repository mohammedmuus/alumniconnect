from django.core.cache import cache
from django.shortcuts import render

from .models import BlockedAddress
from .utils import client_ip


def blocked_ips():
    ips = cache.get("audit:blocked")
    if ips is None:
        ips = set(BlockedAddress.objects.values_list("ip", flat=True))
        cache.set("audit:blocked", ips, 30)
    return ips


class BlockedAddressMiddleware:
    """Refuses every request from an address staff have blocked."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        ip = client_ip(request)
        if ip and ip in blocked_ips():
            if request.path.startswith("/api/"):
                from django.http import JsonResponse

                return JsonResponse({"ok": False, "error": "Access from this address is blocked. Contact the Alumni Connect team."}, status=403)
            return render(request, "error.html", {"status": 403, "title": "Access blocked",
                                                  "text": "Access from this address is blocked. If this is a mistake, contact the Alumni Connect team."}, status=403)
        return self.get_response(request)
