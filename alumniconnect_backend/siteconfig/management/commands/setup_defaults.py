from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand

from accounts.models import StaffGroup
from content.models import Partner, Question, Topic
from events.models import EventType
from profiles.models import School
from siteconfig.models import AppControl, SecuritySettings, SiteSettings

SEED = Path(settings.BASE_DIR) / "assets_src" / "seed"

SCHOOLS = [
    ("Feza Boys", "FB", "feza.png"),
    ("Feza Girls", "FG", "feza.png"),
    ("Feza International", "FIS", "feza.png"),
    ("Feza Zanzibar", "FZ", "feza.png"),
    ("Shamsiye", "SMY", "shamsiye.png"),
]
EVENT_TYPES = [
    ("Reunion", "Registered,Attended,Did not attend", "maroon"),
    ("Career talk", "Registered,Attended,Did not attend", "teal"),
    ("Sports", "Registered,Attended,Did not attend", "teal"),
    ("Chapter meetup", "Registered,Attended,Did not attend", "brass"),
    ("Distribution", "Pending,Collected,Not collected", "maroon"),
]
TOPICS = {
    "blog": [("Reunion", "maroon"), ("Career talk", "teal"), ("Chapters", "brass"), ("Giving", "maroon"), ("Sports", "teal"), ("Mentoring", "brass")],
    "story": [("Engineering", "teal"), ("Medicine", "teal"), ("Technology", "teal"), ("Business", "teal"), ("Education", "teal")],
    "field": [("Engineering", "maroon"), ("Medicine", "maroon"), ("Technology", "maroon"), ("Business", "maroon"), ("Education", "maroon"), ("Law", "maroon")],
}
FULL = ["view", "add", "change", "delete"]
GROUPS = {
    "Membership": ("Members and member questions.", {"members": FULL[:3], "events": ["view"]}),
    "Content": ("Events, blog, stories, testimonials and partners.", {"members": ["view"], "events": FULL, "content": FULL}),
    "Finance": ("Campaigns, donations and paid events.", {"members": ["view"], "events": ["view"], "giving": FULL[:3], "audit": ["view"]}),
}
QUESTIONS = [
    ("Who can join?", "Anyone who studied at one of our schools. Choose your school and the year you finished Form 4 or Form 6 when you sign up."),
    ("Who sees my phone number and email?", "Only the people you allow. You choose this in your profile settings and can change it at any time."),
    ("Can I post a job for my company?", "Yes. Turn on job posting in your profile and post openings from the web or the app."),
    ("How do I close my account?", "Open your profile settings on the web or in the app and choose Close account."),
]


class Command(BaseCommand):
    help = "Creates the schools, event kinds, topics, staff groups and settings the site needs. Safe to run again."

    def handle(self, *args, **options):
        SiteSettings.load(), AppControl.load(), SecuritySettings.load()
        for order, (name, code, logo) in enumerate(SCHOOLS):
            school, created = School.objects.get_or_create(code=code, defaults={"name": name, "order": order})
            if created and (SEED / logo).exists():
                with open(SEED / logo, "rb") as fh:
                    school.logo.save(f"{code.lower()}.png", File(fh), save=True)
        for order, (name, statuses, colour) in enumerate(EVENT_TYPES):
            EventType.objects.get_or_create(name=name, defaults={"statuses": statuses, "colour": colour, "order": order})
        for kind, items in TOPICS.items():
            for order, (name, colour) in enumerate(items):
                Topic.objects.get_or_create(kind=kind, name=name, defaults={"colour": colour, "order": order})
        for name, (about, perms) in GROUPS.items():
            StaffGroup.objects.get_or_create(name=name, defaults={"about": about, "perms": perms})
        if not Question.objects.exists():
            for order, (q, a) in enumerate(QUESTIONS):
                Question.objects.create(question=q, answer=a, order=order)
        if not Partner.objects.exists():
            for order, (name, logo) in enumerate([("Feza Schools", "feza.png"), ("Shamsiye", "shamsiye.png")]):
                partner = Partner(name=name, order=order)
                with open(SEED / logo, "rb") as fh:
                    partner.logo.save(logo, File(fh), save=True)
        self.stdout.write(self.style.SUCCESS("Defaults are in place."))
