import re
from functools import wraps

from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import render


def staff_can(area, action="view"):
    """The staff wall in middleware checks sign in; this checks the group permission for one area."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.can(area, action):
                return render(request, "denied.html", status=403)
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


def super_only(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_superuser:
            return render(request, "denied.html", status=403)
        return view(request, *args, **kwargs)
    return wrapper


def paginate(request, queryset, per_page=25):
    page = Paginator(queryset, per_page).get_page(request.GET.get("page"))
    query = request.GET.copy()
    query.pop("page", None)
    page.query = query.urlencode()
    start = max(page.number - 2, 1)
    page.window = range(start, min(start + 5, page.paginator.num_pages + 1))
    return page


def file_response(data, filename, content_type):
    response = HttpResponse(data, content_type=content_type)
    safe = re.sub(r"[^A-Za-z0-9 ._-]", "", filename).strip() or "export"
    response["Content-Disposition"] = f'attachment; filename="{safe}"'
    return response


def excel(data, filename):
    return file_response(data, filename, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def pdf(data, filename):
    return file_response(data, filename, "application/pdf")
