from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from giving.models import Pledge
from giving.services import remind_pledge


class Command(BaseCommand):
    help = ("Emails a reminder for each open pledge once a day until the day before its campaign's pledge deadline. "
            "Pledges whose proof of payment is waiting for the team are skipped. Run it daily from the server's scheduler.")

    def handle(self, *args, **options):
        today = timezone.localdate()
        recent = timezone.now() - timedelta(hours=20)
        pledges = (Pledge.objects.filter(status="open", proof_at__isnull=True, campaign__pledge_deadline__gt=today)
                   .exclude(reminded_at__gte=recent).exclude(email="").select_related("campaign"))
        sent = 0
        for pledge in pledges:
            remind_pledge(pledge)
            sent += 1
        self.stdout.write(f"{sent} pledge reminder{'s' if sent != 1 else ''} sent.")
