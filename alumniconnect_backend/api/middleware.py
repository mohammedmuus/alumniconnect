import re

from .base import json_error

VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)")


def _parts(value):
    match = VERSION.match(value or "")
    return tuple(int(n) for n in match.groups()) if match else None


class AppVersionMiddleware:
    """
    Old app builds get a clear answer to update before anything else. The
    lowest allowed versions live in App control in management, so a forced
    update never needs a new server release.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith("/api/v1/") and request.path != "/api/v1/config/":
            platform = request.headers.get("X-App-Platform", "")
            version = _parts(request.headers.get("X-App-Version", ""))
            if platform in ("android", "ios") and version:
                from siteconfig.models import AppControl

                control = AppControl.load()
                lowest = _parts(control.min_android if platform == "android" else control.min_ios)
                if lowest and version < lowest:
                    response = json_error("Please update Alumni Connect to keep using it.", 426)
                    response["X-Update-Required"] = "1"
                    return response
        return self.get_response(request)
