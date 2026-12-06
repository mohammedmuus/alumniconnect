from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.urls import reverse
from django.utils import timezone

from emails.utils import send_branded
from messaging.models import Message
from notifications.prefs import wants


class Command(BaseCommand):
    help = "Emails members about messages they have not read for 30 minutes. Run it every 15 minutes from the server's scheduler."

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(minutes=30)
        waiting = (Message.objects.filter(read_at__isnull=True, emailed=False, created_at__lte=cutoff)
                   .select_related("sender", "conversation__user_a__profile", "conversation__user_b__profile"))
        groups = {}
        for msg in waiting:
            reader = msg.conversation.other(msg.sender)
            groups.setdefault((reader.pk, msg.sender_id), (reader, msg.sender, []))[2].append(msg.pk)
        sent = 0
        for reader, sender, ids in groups.values():
            profile = getattr(reader, "profile", None)
            if reader.is_active and reader.email and wants(profile, "message", "email"):
                link = settings.SITE_URL + reverse("messaging:thread", args=[sender.public_id])
                count = len(ids)
                send_branded(reader.email, f"New message from {sender.get_full_name()}", "member_note", {
                    "name": reader.first_name, "button": "Read and reply", "link": link,
                    "lines": [f"{sender.get_full_name()} sent you {count} message{'s' if count != 1 else ''} on Alumni Connect."],
                })
                sent += 1
            Message.objects.filter(pk__in=ids).update(emailed=True)
        self.stdout.write(f"Reminders sent: {sent}")
