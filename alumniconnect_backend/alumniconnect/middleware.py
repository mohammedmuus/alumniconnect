import logging
import re
import secrets
import time

from django.conf import settings
from django.contrib.sessions.backends.base import UpdateError
from django.contrib.sessions.exceptions import SessionInterrupted
from django.contrib.sessions.middleware import SessionMiddleware
from django.utils.cache import patch_vary_headers
from django.utils.http import http_date

log = logging.getLogger("django.request")


PRIVATE_PREFIXES = (f"/{settings.MANAGEMENT_PATH}/", "/portal/", "/api/", "/give/pay/", "/events/pay/")

CSP = (
    "default-src 'self'; "
    "script-src 'self' 'nonce-{nonce}'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "media-src 'self' blob:; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)


class SecurityHeadersMiddleware:
    """Strict nonce based Content Security Policy plus isolation headers."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.csp_nonce = secrets.token_urlsafe(16)
        response = self.get_response(request)
        response.setdefault("Content-Security-Policy", CSP.format(nonce=request.csp_nonce))
        response.setdefault("Permissions-Policy", "camera=(), microphone=(self), geolocation=(), payment=()")
        response.setdefault("Cross-Origin-Resource-Policy", "same-site")
        return response


class PrivatePathMiddleware:
    """Keeps private areas out of search engines and out of browser caches."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith("/portal/") and getattr(request, "user", None) is not None and request.user.is_authenticated:
            from messaging.presence import touch

            touch(request.user)
        if request.path.startswith(PRIVATE_PREFIXES):
            response["X-Robots-Tag"] = "noindex, nofollow, noarchive"
            if "prefetch" in request.headers.get("Sec-Purpose", "") and request.method == "GET" and response.status_code == 200:
                # A next page fetched ahead by the browser is kept for two minutes so it opens at once.
                response["Cache-Control"] = "private, max-age=120"
            elif not getattr(response, "private_cache", False):
                response["Cache-Control"] = "no-store, private"
        return response


_PROTECTED = re.compile(r"(<(pre|textarea|script|style)\b[^>]*>.*?</\2>)", re.S | re.I)
_BETWEEN_TAGS = re.compile(r">\s+<")
_SPACES = re.compile(r"\s{2,}")
_EDGE_START = re.compile(r"^\s+<")
_EDGE_END = re.compile(r">\s+$")


def minify_html(html):
    parts = _PROTECTED.split(html)
    out = []
    for i, part in enumerate(parts):
        kind = i % 3
        if kind == 0:
            part = _BETWEEN_TAGS.sub("><", part)
            part = _EDGE_END.sub(">", _EDGE_START.sub("<", part))
            out.append(_SPACES.sub(" ", part))
        elif kind == 1:
            out.append(part)
    return "".join(out).strip()


class HtmlMinifyMiddleware:
    """Serves HTML on one line. Script, style, pre and textarea blocks are left untouched."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if (
            not getattr(response, "streaming", False)
            and response.get("Content-Type", "").startswith("text/html")
            and response.status_code == 200
        ):
            response.content = minify_html(response.content.decode("utf-8")).encode("utf-8")
            response["Content-Length"] = str(len(response.content))
        return response


# ─────────────────────────────────────────────────────────────
# SEPARATE SIGN INS FOR MEMBERS AND STAFF
# The management area keeps its own session cookie, limited to its
# path. Signing in as a member never signs anyone in to management,
# and staff can be signed in to both at once in one browser.
# ─────────────────────────────────────────────────────────────
STAFF_SESSION_COOKIE = "ac_staff"


class AreaSessionMiddleware(SessionMiddleware):
    def _cookie(self, request):
        prefix = f"/{settings.MANAGEMENT_PATH}/"
        if request.path.startswith(prefix):
            return STAFF_SESSION_COOKIE, prefix
        return settings.SESSION_COOKIE_NAME, settings.SESSION_COOKIE_PATH

    def process_request(self, request):
        name, _ = self._cookie(request)
        request.session = self.SessionStore(request.COOKIES.get(name))

    def process_response(self, request, response):
        try:
            accessed, modified, empty = request.session.accessed, request.session.modified, request.session.is_empty()
        except AttributeError:
            return response
        name, path = self._cookie(request)
        if name in request.COOKIES and empty:
            response.delete_cookie(name, path=path, domain=settings.SESSION_COOKIE_DOMAIN, samesite=settings.SESSION_COOKIE_SAMESITE)
            need_vary = True
        else:
            need_vary = accessed
            if (modified or settings.SESSION_SAVE_EVERY_REQUEST) and not empty:
                if request.session.get_expire_at_browser_close():
                    max_age = expires = None
                else:
                    max_age = request.session.get_expiry_age()
                    expires = http_date(time.time() + max_age)
                if response.status_code < 500:
                    try:
                        request.session.save()
                    except UpdateError:
                        raise SessionInterrupted("The session was deleted before the request finished.")
                    response.set_cookie(name, request.session.session_key, max_age=max_age, expires=expires,
                                        domain=settings.SESSION_COOKIE_DOMAIN, path=path,
                                        secure=settings.SESSION_COOKIE_SECURE or None,
                                        httponly=settings.SESSION_COOKIE_HTTPONLY or None,
                                        samesite=settings.SESSION_COOKIE_SAMESITE)
                    need_vary = True
        if need_vary:
            patch_vary_headers(response, ("Cookie",))
        return response


# ─────────────────────────────────────────────────────────────
# BRANDED ERROR PAGES WHILE DEVELOPING
# With DEBUG on, Django shows its own yellow pages. This swaps them for
# the site's error pages; the full error still prints in the console.
# ─────────────────────────────────────────────────────────────
TECHNICAL_MARK = b'name="robots" content="NONE,NOARCHIVE"'


class FriendlyErrorsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not settings.DEBUG or response.status_code not in (400, 403, 404, 500) or getattr(response, "streaming", False):
            return response
        if not response.get("Content-Type", "").startswith("text/html") or TECHNICAL_MARK not in response.content:
            return response
        from website import views
        page = {400: views.error_400, 403: views.error_403, 404: views.error_404}.get(response.status_code)
        try:
            return page(request) if page else views.error_500(request)
        except Exception:
            log.exception("The error page itself failed")
            return response
