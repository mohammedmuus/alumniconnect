import random
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts.models import User
from content.models import BlogPost, FeaturedProfile, Story, Testimonial, Topic
from events.models import Event, EventType, Registration
from giving.models import Campaign, Donation
from profiles.models import Profile, School

SEED = Path(settings.BASE_DIR) / "assets_src" / "seed"
PEOPLE = [
    ("Neema Mushi", "Class of 2012", "Architect, Dar es Salaam", "Mentor", "person1.jpg"),
    ("Baraka Mwakyusa", "Class of 2018", "Software developer, Nairobi", "Hiring", "person2.jpg"),
    ("Zuhura Salim", "Class of 2015", "Doctor, Istanbul", "Mentor", "person3.jpg"),
    ("Godfrey Lyimo", "Class of 2009", "Civil engineer, Dodoma", "Dodoma chapter", "person5.jpg"),
]
STORIES = [
    ("Godfrey Lyimo", "Class of 2009. Civil engineer, Dodoma", "Engineering", "I found two of my site engineers through this network.", "person5.jpg"),
    ("Zuhura Salim", "Class of 2015. Doctor, Istanbul", "Medicine", "I mentor three students who want to study medicine.", "person3.jpg"),
    ("Baraka Mwakyusa", "Class of 2018. Software developer, Nairobi", "Technology", "My first internship came from a post by a senior from 2011.", "person2.jpg"),
    ("Neema Mushi", "Class of 2012. Architect, Dar es Salaam", "Engineering", "Three of the homes I designed last year were for classmates.", "person1.jpg"),
    ("Hamza Mohamedi", "Class of 2014. Bank officer, Dubai", "Business", "Our Dubai chapter started with five people at one dinner.", ""),
    ("Lucy Mrema", "Class of 2007. Teacher, Mwanza", "Education", "Two of my former students now teach at the same school with me.", ""),
    ("Idrisa Kombo", "Class of 2011. Pharmacist, Zanzibar", "Medicine", "I opened my pharmacy with advice from three graduates in the network.", ""),
]
TESTIMONIALS = [
    ("Neema Mushi", 2012, "I reconnected with my whole class after twelve years. We now meet every December.", "person1.jpg"),
    ("Baraka Mwakyusa", 2018, "My first internship came from a post by a senior from 2011.", "person2.jpg"),
    ("Lucy Mrema", 2007, "The directory is the best part. I searched for engineers in Mwanza and found four of our own.", ""),
    ("Zuhura Salim", 2015, "I mentor three students who want to study medicine. We talk once a month on a call.", "person3.jpg"),
    ("Idrisa Kombo", 2011, "Registering for the reunion took a minute and the ticket was on my phone.", ""),
    ("Godfrey Lyimo", 2009, "I found two of my site engineers through this network.", "person5.jpg"),
    ("Esther Kimaro", 2020, "I asked about scholarships abroad and got three useful replies the same evening.", ""),
    ("Hamza Mohamedi", 2014, "Our Dubai chapter has thirty members now. We meet every few months.", ""),
    ("Pendo Massawe", 2022, "I am still at university and seniors answer my questions about internships.", ""),
    ("Salim Abdallah", 2004, "Seeing what the younger classes are doing makes me proud of the school.", ""),
]
POSTS = [
    ("Reunion", "Photos from the Class of 2006 twenty year reunion", "More than ninety members came back to the campus. Here is what the day looked like.", True),
    ("Career talk", "What we learned about working in medicine abroad", "Three graduates now working in Turkey, Germany and the UK shared how they applied.", False),
    ("Chapters", "The Arusha chapter meets for the first time", "", False),
    ("Giving", "Nineteen students start the new term with fees paid", "Members gave in October and the fund now covers fees for students in Form One to Form Four.", False),
    ("Sports", "Alumni football day results", "Class of 2014 won the final against Class of 2010 on penalties.", False),
    ("Mentoring", "How mentoring works for first year university students", "", False),
]
EVENTS = [
    (20, "Reunion", "Class of 2016, ten years on", "Mbezi campus", 16),
    (34, "Career talk", "Working in medicine abroad", "Online", 19),
    (48, "Distribution", "Eid al-Adha meat distribution", "Feza Boys grounds", 9),
    (62, "Sports", "Alumni football day", "Kigamboni grounds", 8),
    (76, "Chapter meetup", "Arusha chapter dinner", "Arusha", 18),
    (90, "Career talk", "Starting a business in Tanzania", "Online", 20),
]
MEMBERS = [("Rehema", "Mfinanga", "FG", 2013, "Arusha"), ("Agnes", "Temba", "FG", 2013, "Moshi"), ("Khamis", "Said", "SMY", 2010, "Zanzibar"),
           ("Pendo", "Massawe", "FG", 2022, "Dar es Salaam"), ("Salim", "Abdallah", "FB", 2004, "Dar es Salaam"), ("Ramadhani", "Ally", "FB", 2011, "Mwanza"),
           ("Esther", "Kimaro", "FIS", 2020, "Nairobi"), ("Joseph", "Mollel", "FZ", 2016, "Zanzibar")]


def attach(obj, field, name):
    if name and (SEED / name).exists():
        with open(SEED / name, "rb") as fh:
            getattr(obj, field).save(name, File(fh), save=False)


class Command(BaseCommand):
    help = "Adds sample content for a development machine. Refuses to run when DEBUG is false."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo only runs on a development machine.")
        if FeaturedProfile.objects.exists():
            self.stdout.write("Sample content is already there.")
            return
        for order, (name, cls, role, tag, photo) in enumerate(PEOPLE):
            f = FeaturedProfile(name=name, class_label=cls, role=role, tag=tag, note=f"{random.randint(5, 25)} shared connections", order=order)
            attach(f, "photo", photo)
            f.save()
        topics = {t.name: t for t in Topic.objects.all()}
        for order, (name, sub, topic, quote, photo) in enumerate(STORIES):
            s = Story(name=name, subtitle=sub, topic=topics.get(topic), quote=quote, order=order)
            attach(s, "photo", photo)
            s.save()
        for order, (name, year, quote, photo) in enumerate(TESTIMONIALS):
            t = Testimonial(name=name, class_year=year, quote=quote, order=order)
            attach(t, "photo", photo)
            t.save()
        now = timezone.now()
        for i, (topic, title, excerpt, cover) in enumerate(POSTS):
            p = BlogPost(title=title, topic=topics.get(topic), excerpt=excerpt, body=(excerpt or title) + "\n\nMore details will follow in the members area.", published_at=now - timedelta(days=7 * i + 2))
            if cover:
                attach(p, "cover", "reunion.jpg")
            p.save()
        types = {t.name: t for t in EventType.objects.all()}
        for days, kind, title, place, hour in EVENTS:
            start = (now + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)
            Event.objects.create(title=title, event_type=types[kind], place=place, starts_at=start, status="published",
                                 description=f"{title}. Register to get your ticket.", capacity=200 if kind != "Distribution" else 500,
                                 fee=20000 if kind == "Reunion" else 0, payment_mode="azampay" if kind == "Reunion" else "free")
        schools = {s.code: s for s in School.objects.all()}
        for first, last, code, year, city in MEMBERS:
            user = User.objects.create_user(email=f"{first.lower()}.{last.lower()}@example.com", password=None, first_name=first, last_name=last)
            Profile.objects.create(user=user, olevel_school=schools[code], olevel_year=year, approved_at=timezone.now(), city=city, country="Tanzania" if city != "Nairobi" else "Kenya",
                                   headline=random.choice(["Engineer", "Teacher", "Doctor", "Accountant", "Student"]), source=random.choice(["web", "android", "ios"]))
        meat = Event.objects.get(title="Eid al-Adha meat distribution")
        for p in Profile.objects.select_related("user")[:6]:
            Registration.objects.create(event=meat, user=p.user, name=str(p.user), phone="255712000000", member_id=p.member_id)
        campaign = Campaign.objects.create(title="Scholarship fund", summary="Members give to help pay school fees for students who need support. You see how much has been raised and how many students it covers.", goal=60_000_000, impact_label="Students covered", impact_value=19)
        for name, amount in [("Hamza Mohamedi", 600000), ("Neema Mushi", 1000000), ("Salim Abdallah", 2000000), ("Lucy Mrema", 150000)]:
            Donation.objects.create(campaign=campaign, name=name, amount=amount, method="bank", status="paid", paid_at=now)
        self.stdout.write(self.style.SUCCESS("Sample content added."))
