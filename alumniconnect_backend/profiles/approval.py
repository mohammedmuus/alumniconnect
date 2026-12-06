"""
Membership approval. Anyone can join, but a new member can only look
around and like posts until a class representative of their batch, or an
alumni admin, confirms they really studied there. One yes is enough.
Used by the portal, the apps and the management portal.
"""
from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from audit.utils import log
from notifications.models import notify

from .models import Profile

WAIT_DAYS = 7
ASK_EVERY = timedelta(hours=24)
LEVELS = {"olevel": "Form 4 / Year 10", "alevel": "A-level / Year 12-13"}


def batch_q(level, school_id, year):
    """Members of one batch: one school, one year, one level."""
    return Q(**{f"{level}_school_id": school_id, f"{level}_year": year})


def reps_for(profile):
    """Approved class representatives of every batch the member belongs to."""
    q = Q(pk__in=[])
    if profile.olevel_school_id and profile.olevel_year:
        q |= Q(rep_olevel=True) & batch_q("olevel", profile.olevel_school_id, profile.olevel_year)
    if profile.alevel_school_id and profile.alevel_year:
        q |= Q(rep_alevel=True) & batch_q("alevel", profile.alevel_school_id, profile.alevel_year)
    return (Profile.objects.filter(q).filter(approved_at__isnull=False, user__is_active=True).exclude(pk=profile.pk)
            .select_related("user", "olevel_school", "alevel_school").order_by("user__first_name"))


def rep_q(rep):
    """The batches a representative looks after, as a filter on profiles."""
    q = Q(pk__in=[])
    if rep.rep_olevel and rep.olevel_year:
        q |= batch_q("olevel", rep.olevel_school_id, rep.olevel_year)
    if rep.rep_alevel and rep.alevel_year:
        q |= batch_q("alevel", rep.alevel_school_id, rep.alevel_year)
    return q


def waiting_for(rep):
    """Members of the representative's batches who are still waiting."""
    if not rep.is_rep:
        return Profile.objects.none()
    return (Profile.objects.filter(rep_q(rep)).filter(approved_at__isnull=True, user__is_active=True, member_id__isnull=False)
            .exclude(pk=rep.pk).select_related("user", "olevel_school", "alevel_school").order_by("-created_at"))


def can_approve(user, profile):
    if user.is_staff:
        return user.can("members", "change")
    rep = getattr(user, "profile", None)
    return bool(rep and rep.approved and rep.is_rep and Profile.objects.filter(pk=profile.pk).filter(rep_q(rep)).exists())


def waited_long(profile):
    return profile.approved_at is None and timezone.now() - profile.created_at >= timedelta(days=WAIT_DAYS)


def _ask(profile, again=False):
    link = reverse("portal:approvals")
    name = profile.user.get_full_name()
    text = (f"{name} is still waiting. Do you know them from your class?" if again
            else f"{name} joined from your class. Do you know them?")
    for rep in reps_for(profile):
        notify(rep.user, "approval", text, link=link, actor=profile.user,
               email_subject=f"Do you know {name}?",
               email_lines=[text, f"{profile.class_label}.", "If you do, approve them so they can take part. If you do not, leave it and an admin will check."],
               button="See who is waiting")


def announce(profile):
    """Tells the batch representatives that someone new joined."""
    if profile.approved_at is None:
        _ask(profile)


def ask_reps(profile):
    """The waiting member asks their representatives again. Once a day at most. Returns an error or ""."""
    if profile.approved_at is not None:
        return "You are already approved."
    if profile.reps_asked_at and timezone.now() - profile.reps_asked_at < ASK_EVERY:
        return "We already reminded your class representatives today. Please try again tomorrow."
    if not reps_for(profile).exists():
        return "Your class has no representative on Alumni Connect yet. Please contact the alumni admins."
    _ask(profile, again=True)
    profile.reps_asked_at = timezone.now()
    profile.save(update_fields=["reps_asked_at"])
    return ""


def approve(by, profile, request=None):
    """Approves a waiting member. Returns an error or ""."""
    if profile.approved_at is not None:
        return "Already approved."
    if not can_approve(by, profile):
        return "Only a class representative of their batch or an alumni admin can approve them."
    profile.approved_at = timezone.now()
    profile.approved_by = by
    profile.save(update_fields=["approved_at", "approved_by"])
    if request is not None:
        log(request, "member_approved", profile.user, f"Approved by {by.get_full_name() or by.email}")
    notify(profile.user, "approval", "You are approved. You can now post, message, connect and take part in everything.",
           link=reverse("portal:home"), actor=by if not by.is_staff else None,
           email_subject="You are approved",
           email_lines=["You are approved on Alumni Connect.", "You can now post, message, connect with classmates, apply for jobs and register for events."],
           button="Open Alumni Connect")
    return ""


def admin_contact():
    from siteconfig.models import SiteSettings

    site = SiteSettings.load()
    return {"email": site.email, "phone": site.phone, "site_url": settings.SITE_URL}
