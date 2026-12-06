from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts.models import User
from jobs.models import Job
from mentoring.models import MentorOffer
from profiles.models import Profile, School

SEED = Path(settings.BASE_DIR) / "assets_src" / "seed"

MENTORS = [
    # first, last, email, school code, year, headline, city, photo, topics, about, mode
    ("Zuhura", "Salim", "zuhura.salim@example.com", "FG", 2015, "Doctor", "Istanbul", "person3.jpg",
     "Medicine, Study abroad, University applications", "For students who want to study medicine at home or abroad. I share what the applications and the first years are like.", "online"),
    ("Godfrey", "Lyimo", "godfrey.lyimo@example.com", "FB", 2009, "Civil engineer", "Dodoma", "person5.jpg",
     "Engineering, Site work, Internships", "Engineering students and young engineers looking for their first site placement.", "both"),
    ("Neema", "Mushi", "neema.mushi@example.com", "FG", 2012, "Architect", "Dar es Salaam", "person1.jpg",
     "Architecture, Design, Portfolios", "I review portfolios and talk through studying architecture and finding a first job.", "online"),
]

JOBS = [
    ("Junior site engineer", "Lyimo Builders", "Dodoma", "full_time", "on_site", 30, "godfrey.lyimo@example.com",
     "We are looking for a civil engineering graduate to join our road and building sites in Dodoma. You will work with two senior engineers."),
    ("Front end developer internship", "Pwani Tech Hub", "Dar es Salaam", "internship", "hybrid", 21, "",
     "Three month paid internship for a student or recent graduate who knows HTML, CSS and JavaScript."),
    ("Accounts assistant", "Kilimo Bora Traders", "Arusha", "full_time", "on_site", 25, "",
     "Keep records, prepare invoices and help with monthly reports. A diploma or degree in accounting is needed."),
    ("Clinical officer", "Afya Njema Clinic", "Zanzibar", "full_time", "on_site", 40, "",
     "A clinic in Stone Town needs a registered clinical officer for day shifts."),
    ("Architecture assistant", "Mushi Studio", "Dar es Salaam", "part_time", "hybrid", 18, "neema.mushi@example.com",
     "Help with drawings and 3D models for homes and small offices. Students in their final year are welcome."),
]


class Command(BaseCommand):
    help = "Adds sample mentors and jobs and shows them on the home page. Development only."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_jobs_mentors only runs on a development machine.")
        # An earlier version of this sample added a mentor that is no longer wanted.
        User.objects.filter(email="ally.omary@example.com").delete()
        schools = {s.code: s for s in School.objects.all()}
        if not schools:
            raise CommandError("Run python manage.py setup_defaults first.")
        made = 0
        for first, last, email, code, year, headline, city, photo, topics, about, mode in MENTORS:
            user = User.objects.filter(email=email).first()
            if user is None:
                user = User.objects.create_user(email=email, first_name=first, last_name=last)
            profile = getattr(user, "profile", None)
            if profile is None:
                profile = Profile(user=user, olevel_school=schools[code], olevel_year=year, source="web", approved_at=timezone.now())
            profile.headline, profile.city, profile.country, profile.mentors = headline, city, "Tanzania" if city != "Istanbul" else "Turkey", True
            if not profile.photo and (SEED / photo).exists():
                with open(SEED / photo, "rb") as fh:
                    profile.photo.save(photo, File(fh), save=False)
            profile.save()
            _, created = MentorOffer.objects.update_or_create(
                mentor=user, defaults={"topics": topics, "about": about, "mode": mode, "places": 3, "is_open": True, "show_on_website": True},
            )
            made += created
        today = timezone.localdate()
        for title, workplace, location, kind, mode, days, owner_email, description in JOBS:
            owner = User.objects.filter(email=owner_email).first() if owner_email else User.objects.filter(is_superuser=True).first()
            Job.objects.get_or_create(
                title=title, workplace=workplace,
                defaults={"owner": owner, "location": location, "kind": kind, "work_mode": mode, "closes_on": today + timedelta(days=days),
                          "description": description, "apply_link": owner_email or "jobs@alumniconnect.co.tz", "show_on_website": True},
            )
        self.stdout.write(self.style.SUCCESS(f"Mentors and jobs are in place ({made} new mentors)."))
