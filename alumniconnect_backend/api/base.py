from django.core.paginator import Paginator
from django.http import JsonResponse
from rest_framework import status
from rest_framework.response import Response

from alumniconnect.ratelimit import over_limit


PAGE_SIZE = 20


# ─────────────────────────────────────────────────────────────
# SMALL HELPERS
# ─────────────────────────────────────────────────────────────
def ok(data=None, message="", code=status.HTTP_200_OK):
    body = {"ok": True}
    if data:
        body.update(data)
    if message:
        body["message"] = message
    return Response(body, status=code)


def fail(message, code=status.HTTP_400_BAD_REQUEST, fields=None):
    body = {"ok": False, "error": message}
    if fields:
        body["fields"] = fields
    return Response(body, status=code)


def form_fail(form):
    """A Django form's errors for the app: the first message plus every field's messages."""
    errors = {name: [str(e) for e in errs] for name, errs in form.errors.items()}
    first = next((msgs[0] for msgs in errors.values() if msgs), "Please check the details and try again.")
    return fail(first, fields=errors)


def limited(request, key, limit, seconds):
    return over_limit(f"api:{key}:{request.user.pk if request.user.is_authenticated else request.META.get('REMOTE_ADDR')}", limit, seconds)


def page_of(request, queryset, size=PAGE_SIZE):
    """One page plus whether more follow. The app asks for ?page=2 and so on."""
    page = Paginator(queryset, size).get_page(request.query_params.get("page"))
    return page, {"page": page.number, "has_more": page.has_next(), "total": page.paginator.count}


def text(request, name, length):
    return str(request.data.get(name, "") or "").strip()[:length]


def flag(request, name):
    value = request.data.get(name)
    return value in (True, "true", "True", "1", 1, "on")


def json_error(message, code):
    return JsonResponse({"ok": False, "error": message}, status=code)
