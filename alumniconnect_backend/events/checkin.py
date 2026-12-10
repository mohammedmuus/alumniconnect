"""
Checking tickets at the door. The ticket QR opens a page on the website.
An alumni superadmin, or a class representative of the ticket holder's own
class, signs in there and moves the registration to its next status, for
example from Waiting to Collected. The event's counts update at once.
"""
from django.conf import settings
from django.db.models import Count, Sum
from django.urls import reverse

from profiles.approval import rep_q
from profiles.models import Profile


def ticket_url(code):
    return f"{settings.SITE_URL}{reverse('website:ticket_check', args=[code])}"


def can_check(user, registration):
    """Superadmins check any ticket. A class representative checks tickets of members of the classes they look after."""
    if not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser:
        return True
    rep = getattr(user, "profile", None)
    if not rep or not rep.approved or not rep.is_rep or registration.user_id is None:
        return False
    return Profile.objects.filter(user_id=registration.user_id).filter(rep_q(rep)).exists()


def tally(event):
    rows = {r["status"]: r for r in event.registrations.values("status").annotate(n=Count("id"), people=Sum("people"))}
    return [{"status": s, "n": rows.get(s, {}).get("n", 0), "people": rows.get(s, {}).get("people") or 0} for s in event.event_type.status_list]
