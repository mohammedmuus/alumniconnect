"""Interests and suggestions for the apps."""
from django.core.cache import cache
from rest_framework.decorators import api_view

from tastes import services as tastes
from tastes.models import Interest

from . import serial
from .base import ok
from .views_work import _offer


@api_view(["GET", "POST"])
def interests(request):
    """GET lists every interest and which the member chose. POST {"ids": [...]} saves the choice."""
    if request.method == "POST":
        raw = request.data.get("ids") or []
        ids = [int(i) for i in raw if str(i).isdigit()][:30] if isinstance(raw, list) else []
        tastes.set_chosen(request.user, ids)
        cache.delete(f"foryou:{request.user.pk}")
    picked = tastes.chosen(request.user)
    return ok({"interests": [{"id": i.pk, "name": i.name, "on": i.pk in picked} for i in Interest.objects.filter(is_active=True)]},
              "Saved." if request.method == "POST" else "")


@api_view(["GET"])
def for_you(request):
    """Three jobs, events and mentors picked for the member."""
    found = tastes.picks(request.user)
    return ok({"jobs": [serial.job(request, j, request.user) for j in found["jobs"]],
               "events": [serial.event(request, e) for e in found["events"]],
               "mentors": [_offer(request, o) for o in found["mentors"]]})
