from django.core.management.base import BaseCommand

from events.followup import ended_events, missed


class Command(BaseCommand):
    help = "After an event's day is over, marks everyone who did not come and sends them a note to visit the alumni office. Safe to run every day."

    def handle(self, *args, **options):
        sent = sum(missed(event) for event in ended_events())
        self.stdout.write(f"{sent} missed event note{'s' if sent != 1 else ''} sent.")
