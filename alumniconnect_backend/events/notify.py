from django.conf import settings
from django.urls import reverse

from accounts.models import User
from emails.utils import send_branded
from messaging.services import send_note
from notifications.models import notify


def _event_staff():
    """Active staff who can approve events: super admins and groups with change on events."""
    people = User.objects.filter(is_staff=True, is_active=True).select_related("staff_group")
    return [u.email for u in people if u.can("events", "change")]


def event_created(event):
    """A member posted an event. Tell the member what happens next and tell the staff."""
    creator = event.created_by
    manage_link = settings.SITE_URL + reverse("dashboard:event_edit", args=[event.pk])
    if creator and creator.email:
        template = "event_waiting" if event.status == "pending" else "event_live"
        subject = "Your event is waiting for review" if event.status == "pending" else "Your event is live"
        send_branded(creator.email, subject, template, {"event": event, "name": creator.first_name, "link": settings.SITE_URL + reverse("portal:event", args=[event.slug])})
    staff = _event_staff()
    if staff:
        subject = f"Event to review: {event.title}" if event.status == "pending" else f"New member event: {event.title}"
        send_branded(staff, subject, "event_staff_alert", {"event": event, "link": manage_link})


def event_reviewed(event):
    """Staff approved or sent back a member's event."""
    creator = event.created_by
    if not creator or creator.is_staff or not creator.email:
        return
    if event.status == "published":
        from feed.services import share_event
        share_event(event)
        text = f"{event.title} is approved and open for registration."
        if event.is_paid and event.payment_mode == "azampay":
            text += " Fees go into the Alumni Connect account and we send the money to you."
        notify(creator, "event", text, reverse("portal:event", args=[event.slug]))
        remind_reps(event)
        send_branded(creator.email, "Your event is approved", "event_live", {"event": event, "name": creator.first_name, "link": settings.SITE_URL + reverse("portal:event", args=[event.slug]), "approved": True})
    elif event.status == "rejected":
        notify(creator, "event", f"{event.title} needs a change before it goes live.", reverse("portal:event", args=[event.slug]))
        send_branded(creator.email, "Your event needs a change", "event_returned", {"event": event, "name": creator.first_name})


def registration_received(event, member, reg):
    """Member events: the organiser hears about each registration by notification, message and email."""
    organiser = event.created_by
    if organiser is None or organiser.pk == member.pk or not hasattr(organiser, "profile"):
        return
    places = f"{reg.people} place{'s' if reg.people != 1 else ''}"
    send_note(member, organiser, f"I registered for {event.title}, {places}.")
    notify(organiser, "event", f"{member} registered for {event.title}, {places}.", reverse("portal:event_people", args=[event.slug]), actor=member,
           email_subject=f"New registration for {event.title}", button="See who is coming",
           email_lines=[f"{member} registered for {event.title}, {places}."])


def remind_reps(event):
    """Asks every class representative, once, to remind their class to register. Only for published events that asked for it."""
    from django.utils import timezone

    from profiles.models import Profile

    if not event.remind_reps or event.reps_reminded_at or event.status != "published":
        return 0
    type(event).objects.filter(pk=event.pk).update(reps_reminded_at=timezone.now())
    link = settings.SITE_URL + reverse("portal:event", args=[event.slug])
    when = timezone.localtime(event.starts_at).strftime("%A %d %B %Y, %H:%M")
    reps = (Profile.objects.filter(approved_at__isnull=False, user__is_active=True)
            .filter(models_q_reps()).exclude(user=event.created_by).select_related("user"))
    count = 0
    for rep in reps:
        notify(rep.user, "event", f"Please remind your class to register for {event.title}.", reverse("portal:event", args=[event.slug]))
        if rep.user.email:
            send_branded(rep.user.email, f"Please remind your class: {event.title}", "event_reps_remind",
                         {"event": event, "name": rep.user.first_name, "link": link, "when": when})
        count += 1
    return count


def models_q_reps():
    from django.db.models import Q

    return (Q(rep_olevel=True) & Q(olevel_year__isnull=False)) | (Q(rep_alevel=True) & Q(alevel_year__isnull=False))


def payout_sent(payout):
    """Tells the organiser we sent them the money collected for their event."""
    event = payout.event
    creator = event.created_by
    if creator is None:
        return
    text = f"We sent you {payout.amount:,} TSh collected for {event.title}. Reference {payout.reference}."
    notify(creator, "event", text, reverse("portal:event", args=[event.slug]), email_subject=f"Money sent for {event.title}",
           email_lines=[text, f"Sent to {payout.get_method_display()} {payout.sent_to}."], button="Open the event")
