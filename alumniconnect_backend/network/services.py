from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from alumniconnect.ratelimit import over_limit
from notifications.models import notify

from .models import Connection

ACTIONS = ("connect", "ask", "accept", "ignore", "withdraw", "remove")


def connection_action(me, other, action):
    """Connect, accept, ignore, withdraw or remove. Returns (ok, message). Used by the portal and the app."""
    from .models import Block

    if action in ("connect", "ask", "accept") and Block.between(me, other):
        return False, "You cannot connect with this member."
    row = Connection.between(me, other)
    if action == "connect":
        if row and row.status == "accepted":
            return True, ""
        if row and row.from_user_id == other.pk:
            row.status, row.responded_at = "accepted", timezone.now()
            row.save(update_fields=["status", "responded_at"])
            accepted(me, other)
            return True, f"You are now connected with {other.first_name}."
        if not row:
            if over_limit(f"connect:{me.pk}", 40, 86400):
                return False, "You have sent many invitations today. Please try again tomorrow."
            Connection.objects.create(from_user=me, to_user=other)
            notify(other, "connection", f"{me} wants to connect with you.", reverse("network:directory"), actor=me,
                   email_subject=f"{me} wants to connect", button="See the invitation")
            return True, f"Invitation sent to {other.first_name}."
        return True, ""
    if action == "ask":
        # A private profile: asking sends a connection invitation that says
        # the member wants to see the profile. Connected members see it all.
        if row and row.status == "accepted":
            return True, ""
        if row and row.from_user_id == other.pk:
            return connection_action(me, other, "connect")
        if row:
            if not row.asked_profile:
                row.asked_profile = True
                row.save(update_fields=["asked_profile"])
            return True, f"{other.first_name} will see that you asked to see their profile."
        if over_limit(f"connect:{me.pk}", 40, 86400):
            return False, "You have sent many invitations today. Please try again tomorrow."
        Connection.objects.create(from_user=me, to_user=other, asked_profile=True)
        notify(other, "connection", f"{me} asked to see your profile. Accept to connect and share it.", reverse("network:directory"), actor=me,
               email_subject=f"{me} asked to see your profile", button="See the request",
               email_lines=[f"{me} would like to see your Alumni Connect profile.", "Your profile is private, so only your connections see your about and details. Accept the invitation to connect and share it."])
        return True, f"Request sent. {other.first_name} will see that you asked to see their profile."
    if action in ("accept", "ignore"):
        if row and row.from_user_id == other.pk and row.status in ("pending", "ignored"):
            row.status, row.responded_at = ("accepted" if action == "accept" else "ignored"), timezone.now()
            row.save(update_fields=["status", "responded_at"])
            if action == "accept":
                accepted(me, other)
            return True, f"You are now connected with {other.first_name}." if action == "accept" else "Invitation ignored."
        return True, ""
    if action == "withdraw":
        if row and row.from_user_id == me.pk and row.status != "accepted":
            row.delete()
            return True, "Invitation withdrawn."
        return True, ""
    if action == "remove":
        if row and row.status == "accepted":
            row.delete()
            return True, f"{other.first_name} is no longer a connection."
        return True, ""
    return False, "That action is not known."


def accepted(me, other):
    notify(other, "connection", f"{me} accepted your invitation. You are now connected.", reverse("portal:member", args=[me.public_id]), actor=me)


def block(me, other):
    """Blocks a member: ends any connection or invitation between the two."""
    from .models import Block

    Block.objects.get_or_create(blocker=me, blocked=other)
    Connection.objects.filter(Q(from_user=me, to_user=other) | Q(from_user=other, to_user=me)).delete()
    return f"{other.first_name} is blocked. You will not see each other in Alumni Connect."


def unblock(me, other):
    from .models import Block

    Block.objects.filter(blocker=me, blocked=other).delete()
    return f"{other.first_name} is unblocked."


def report(me, other, reason, note=""):
    """Saves a report for the team and lets the staff who handle content know."""
    from .models import REPORT_REASONS, MemberReport

    if reason not in dict(REPORT_REASONS):
        return False, "Choose a reason."
    if over_limit(f"report:{me.pk}", 10, 86400):
        return False, "You have sent many reports today. Please try again tomorrow."
    if MemberReport.objects.filter(member=other, reporter=me, resolved_at__isnull=True).exists():
        return True, "Thanks. Your report is already with the team."
    MemberReport.objects.create(member=other, reporter=me, reason=reason, note=(note or "").strip()[:600])
    return True, "Thanks for telling us. The team will look at it."
