"""
Emails after an event. Someone marked as come or collected gets a thank you
once. After the event's day is over, everyone still at the first status is
marked as not come, if the kind has that status, and gets a note that we
missed them and can visit the alumni office.
"""
from datetime import timedelta

from django.utils import timezone

from emails.utils import send_branded

from .models import Event, Registration

LOOK_BACK_DAYS = 14


def _email(reg):
    if reg.email:
        return reg.email
    return reg.user.email if reg.user_id and reg.user.email else ""


def thank(reg):
    """Sends the thank you once, when the registration reaches the event kind's done status."""
    if reg.thanked_at or reg.status != reg.event.event_type.done_status:
        return False
    to = _email(reg)
    Registration.objects.filter(pk=reg.pk).update(thanked_at=timezone.now())
    reg.thanked_at = timezone.now()
    if to:
        send_branded(to, f"Thank you for coming to {reg.event.title}", "event_thanks", {"reg": reg, "event": reg.event})
    return True


def thank_many(regs):
    return sum(1 for reg in regs if thank(reg))


def ended_events(now=None):
    """Events whose day is over, from the last two weeks, so an old event never sends a late note."""
    today = timezone.localdate(now or timezone.now())
    events = Event.objects.filter(status="published", starts_at__gte=timezone.now() - timedelta(days=LOOK_BACK_DAYS + 7)).select_related("event_type")
    for event in events:
        last_day = timezone.localdate(event.ends_at or event.starts_at)
        if today - timedelta(days=LOOK_BACK_DAYS) <= last_day < today:
            yield event


def missed(event):
    """Marks and emails everyone still at the first status of an event whose day is over."""
    kind = event.event_type
    first = kind.status_list[0]
    waiting = [s for s in (first, kind.missed_status) if s and s != kind.done_status]
    sent = 0
    for reg in event.registrations.filter(status__in=waiting, missed_at__isnull=True).select_related("user", "event__event_type"):
        fields = ["missed_at", "updated_at"]
        if kind.missed_status and reg.status == first:
            reg.status = kind.missed_status
            fields.append("status")
        reg.missed_at = timezone.now()
        reg.save(update_fields=fields)
        to = _email(reg)
        if to:
            send_branded(to, f"We missed you at {event.title}", "event_missed", {"reg": reg, "event": event})
            sent += 1
    return sent
