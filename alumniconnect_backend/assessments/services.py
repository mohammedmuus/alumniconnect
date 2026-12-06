from django.conf import settings
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from messaging.services import send_note
from notifications.models import notify

from .models import Answer, TestInvite


def send_test_invites(test, users, sender, message=""):
    sent = 0
    for user in users:
        try:
            with transaction.atomic():
                invite = TestInvite.objects.create(test=test, user=user)
        except IntegrityError:
            continue
        link = reverse("assessments:take", args=[invite.pk])
        lines = [f"{sender} invited you to take {test.title}.", f"You will have {test.minutes} minutes once you open it."]
        if test.closes_at:
            lines.append(f"Take it before {timezone.localtime(test.closes_at):%d %b %Y, %H:%M}.")
        if message:
            lines.append(message)
        if getattr(sender, "profile", None) is not None:
            send_note(sender, user, "\n".join(lines + ["Open the test here: " + settings.SITE_URL + link]))
        notify(user, "job", f"{sender} invited you to take {test.title}.", link, actor=sender,
               email_subject=f"Test invitation: {test.title}", button="Open the test", email_lines=lines)
        sent += 1
    return sent


def mark(invite):
    """Marks multiple choice answers and adds any short answer points already given."""
    total, waiting = 0, False
    answers = {a.question_id: a for a in invite.answers.all()}
    for q in invite.test.questions.all():
        a = answers.get(q.pk)
        if q.kind == "choice":
            points = q.points if a and a.choice is not None and a.choice == q.answer else 0
            if a and a.points != points:
                a.points = points
                a.save(update_fields=["points"])
            total += points
        elif a and a.text.strip():
            if a.points is None:
                waiting = True
            else:
                total += a.points
    invite.score, invite.needs_marking = total, waiting
    invite.save(update_fields=["score", "needs_marking"])
    return invite


def ensure_answers(invite):
    for q in invite.test.questions.all():
        Answer.objects.get_or_create(invite=invite, question=q)


GRACE_SECONDS = 30


def start_test(invite):
    if invite.status == "invited" and not invite.test.is_closed:
        invite.status, invite.started_at = "started", timezone.now()
        invite.save(update_fields=["status", "started_at"])
        ensure_answers(invite)


def save_answers(invite, data):
    """Saves answers unless the time ran out more than a few seconds ago. Returns True when it is too late."""
    late = (timezone.now() - invite.ends_at()).total_seconds() > GRACE_SECONDS
    if not late:
        for a in invite.answers.select_related("question"):
            key = f"q{a.question_id}"
            if a.question.kind == "choice":
                raw = str(data.get(key, "") or "")
                a.choice = int(raw) if raw.isdigit() and int(raw) < len(a.question.choices) else None
                a.save(update_fields=["choice"])
            else:
                a.text = str(data.get(key) or "")[:3000]
                a.save(update_fields=["text"])
    return late


def finish_test(invite):
    from django.urls import reverse

    from notifications.models import notify

    invite.status, invite.submitted_at = "submitted", timezone.now()
    invite.save(update_fields=["status", "submitted_at"])
    mark(invite)
    notify(invite.test.owner, "job", f"{invite.user} finished {invite.test.title}.", reverse("hiring:test", args=[invite.test_id]), actor=invite.user)

