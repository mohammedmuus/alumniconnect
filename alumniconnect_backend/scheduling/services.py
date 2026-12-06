from django.conf import settings
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from messaging.services import send_note
from notifications.models import notify

from .models import Invite


def describe(session):
    """Short lines about where and when, used in messages and emails."""
    lines = []
    slots = list(session.slots.all())
    if slots:
        when = "; ".join(timezone.localtime(s.starts_at).strftime("%a %d %b, %H:%M") for s in slots[:6])
        lines.append(f"Time{'s' if len(slots) > 1 else ''}: {when}" + (" and more" if len(slots) > 6 else ""))
    if session.is_online:
        lines.append("Online. The meeting link is on the invitation.")
    else:
        lines.append(f"Place: {session.venue}" if session.venue else "In person")
    return lines


def send_invites(session, users, sender, message=""):
    """Invites each member once. Each one gets a notification, a message and an email. Returns how many were new."""
    sent = 0
    for user in users:
        try:
            with transaction.atomic():
                invite = Invite.objects.create(session=session, user=user, message=message[:800])
        except IntegrityError:
            continue
        link = reverse("scheduling:invite", args=[invite.pk])
        lines = [f"{sender} invited you to {session.title}."] + describe(session)
        if message:
            lines.append(message)
        if getattr(sender, "profile", None) is not None:
            send_note(sender, user, "\n".join(lines + ["Open the invitation to choose a time and reply: " + settings.SITE_URL + link]))
        notify(user, "event", f"{sender} invited you to {session.title}. Choose a time and reply.", link, actor=sender,
               email_subject=f"Invitation: {session.title}", button="Open the invitation", email_lines=lines)
        sent += 1
    return sent


def save_session(form, slots, user, kind, job=None):
    """Saves the session and its time slots. Slots someone already booked are kept."""
    with transaction.atomic():
        obj = form.save(commit=False)
        obj.kind, obj.job = kind, job
        if not obj.owner_id:
            obj.owner = user
        obj.save()
        keep = []
        for begins, ends, cap in slots:
            slot, _ = obj.slots.get_or_create(starts_at=begins, ends_at=ends, defaults={"capacity": cap})
            if slot.capacity != cap:
                slot.capacity = cap
                slot.save(update_fields=["capacity"])
            keep.append(slot.pk)
        obj.slots.exclude(pk__in=keep).filter(invites__isnull=True).delete()
    return obj


def cancel_session(session, by):
    """Marks the session cancelled and tells everyone who had not declined."""
    session.cancelled_at = timezone.now()
    session.save(update_fields=["cancelled_at"])
    for invite in session.invites.exclude(status__in=["declined", "cancelled"]).select_related("user"):
        invite.status = "cancelled"
        invite.save(update_fields=["status"])
        notify(invite.user, "event", f"{session.title} is cancelled.", reverse("scheduling:invite", args=[invite.pk]), actor=by,
               email_subject=f"Cancelled: {session.title}", email_lines=[f"{session.title} is cancelled. We are sorry for the change."])


def session_rows(session):
    """Rows for the schedule download: who was invited, their reply and the time they chose."""
    headers = ["Name", "Member ID", "Email", "Phone", "Reply", "Time"]
    rows = [[i.user.get_full_name(), i.user.profile.member_id or "", i.user.email, i.user.phone, i.get_status_display(),
             timezone.localtime(i.slot.starts_at).strftime("%a %d %b %Y, %H:%M") if i.slot else ""]
            for i in session.invites.select_related("user__profile", "slot")]
    return headers, rows


def owner_link(session):
    return reverse("hiring:session", args=[session.pk]) if session.job_id else reverse("mentorship:programme", args=[session.pk])


def respond_invite(invite, user, answer, slot_id):
    """Declines, or books a time under a lock so a slot never takes more people than it has places. Returns (ok, message)."""
    from .models import Slot

    session = invite.session
    if session.cancelled_at or invite.status == "cancelled":
        return False, "This invitation is cancelled."
    if answer == "decline":
        invite.status, invite.slot, invite.responded_at = "declined", None, timezone.now()
        invite.save(update_fields=["status", "slot", "responded_at"])
        notify(session.owner, "event", f"{user} declined {session.title}.", owner_link(session), actor=user)
        return True, "You declined the invitation."
    with transaction.atomic():
        slot = Slot.objects.select_for_update().filter(pk=slot_id if str(slot_id or "").isdigit() else 0, session=session, starts_at__gte=timezone.now()).first()
        if slot is None:
            return False, "Choose a time."
        if slot.invites.filter(status="accepted").exclude(pk=invite.pk).count() >= slot.capacity:
            return False, "That time just filled up. Please choose another."
        invite.status, invite.slot, invite.responded_at = "accepted", slot, timezone.now()
        invite.save(update_fields=["status", "slot", "responded_at"])
    when = timezone.localtime(slot.starts_at).strftime("%a %d %b, %H:%M")
    notify(session.owner, "event", f"{user} accepted {session.title} for {when}.", owner_link(session), actor=user,
           email_subject=f"{user} accepted {session.title}", email_lines=[f"{user} chose {when} for {session.title}."])
    return True, f"You are booked for {when}."

