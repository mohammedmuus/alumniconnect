from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db.models import F
from django.utils import timezone

from accounts.models import User
from content.models import Topic
from events.models import Event, Registration
from feed.models import Comment, Like, Post, PostMedia
from feed.services import share_job
from feed.uploads import check
from jobs.models import Job
from mentoring.models import MentorOffer
from messaging.models import Conversation, Message
from network.models import Connection

SEED = Path(settings.BASE_DIR) / "assets_src" / "seed"
MAIN = "rehema.mfinanga@example.com"
FIELDS = {
    "neema.mushi@example.com": "Engineering", "godfrey.lyimo@example.com": "Engineering", "zuhura.salim@example.com": "Medicine",
    "joseph.mollel@example.com": "Technology", "esther.kimaro@example.com": "Education", "ramadhani.ally@example.com": "Business",
    "salim.abdallah@example.com": "Law", "pendo.massawe@example.com": "Technology", "khamis.said@example.com": "Business",
    "agnes.temba@example.com": "Education", MAIN: "Business",
}
AVAILABLE = {"zuhura.salim@example.com": "Tue, 7 PM", "godfrey.lyimo@example.com": "Sat, 10 AM", "neema.mushi@example.com": "Mon, 6 PM"}


class Command(BaseCommand):
    help = "Adds sample posts, connections, messages and a ticket for trying the member portal. Development only."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_portal only runs on a development machine.")
        users = {u.email: u for u in User.objects.filter(email__in=FIELDS.keys()).select_related("profile")}
        main = users.get(MAIN)
        if main is None or not hasattr(main, "profile"):
            raise CommandError("Run python manage.py seed_demo and seed_jobs_mentors first.")
        fields = {t.name: t for t in Topic.objects.filter(kind="field")}
        if not fields:
            raise CommandError("Run python manage.py setup_defaults first.")
        for email, name in FIELDS.items():
            if email in users and hasattr(users[email], "profile"):
                users[email].profile.__class__.objects.filter(user=users[email]).update(field=fields.get(name))
        for email, when in AVAILABLE.items():
            MentorOffer.objects.filter(mentor__email=email).update(available=when)

        def u(email):
            return users.get(email)

        for email in ("neema.mushi@example.com", "godfrey.lyimo@example.com", "zuhura.salim@example.com"):
            if u(email):
                Connection.objects.get_or_create(from_user=u(email), to_user=main, defaults={"status": "accepted", "responded_at": timezone.now()})
        for email in ("pendo.massawe@example.com", "khamis.said@example.com", "agnes.temba@example.com"):
            if u(email):
                Connection.objects.get_or_create(from_user=u(email), to_user=main)

        if not Post.objects.filter(author__email__in=FIELDS.keys(), kind__in=["post", "question"]).exists():
            self._posts(u, main)
        for job in Job.objects.filter(owner__email__in=FIELDS.keys(), status="open"):
            share_job(job)

        zuhura = u("zuhura.salim@example.com")
        if zuhura and not Conversation.find(main, zuhura):
            conv = Conversation.start(main, zuhura)
            now = timezone.now()
            lines = [(main, "Hi Zuhura, I saw you mentor students who want to study medicine. My younger sister finishes Form Six this year.", 50),
                     (zuhura, "Hi Rehema, happy to help. Which countries is she looking at?", 38),
                     (main, "Turkey or Tanzania. Can I send you her CV?", 31),
                     (zuhura, "Yes, send me her CV and I will look tonight.", 22)]
            for sender, body, minutes in lines:
                msg = Message.objects.create(conversation=conv, sender=sender, body=body, read_at=now if sender == main else None)
                Message.objects.filter(pk=msg.pk).update(created_at=now - timedelta(minutes=minutes))
            Conversation.objects.filter(pk=conv.pk).update(last_at=now - timedelta(minutes=22))

        event = Event.objects.filter(status="published", starts_at__gte=timezone.now(), fee=0).first()
        if event and not Registration.objects.filter(event=event, user=main).exists():
            Registration.objects.create(event=event, user=main, name=main.get_full_name(), email=main.email, member_id=main.profile.member_id or "")
        self.stdout.write(self.style.SUCCESS("Portal sample data is in place. Sign in as rehema.mfinanga@example.com."))

    def _posts(self, u, main):
        now = timezone.now()
        samples = [
            ("neema.mushi@example.com", "post", "all", "What a day at the Class of 2006 reunion. Thank you to everyone who came back to campus and to the students who showed us around.", ["reunion.jpg"], 5),
            ("agnes.temba@example.com", "post", "class", "Class of 2013, we are planning a small dinner in Zanzibar in March. Reply here if you can come so we can book a place.", [], 26),
            ("zuhura.salim@example.com", "question", "all", "Has anyone here studied in Istanbul recently? A student asked me about the cost of living for a first year.", [], 50),
        ]
        for email, kind, audience, body, photos, hours in samples:
            author = u(email)
            if not author:
                continue
            post = Post(author=author, kind=kind, body=body, audience=audience)
            post.set_audience(author.profile)
            post.save()
            Post.objects.filter(pk=post.pk).update(published_at=now - timedelta(hours=hours))
            for order, photo in enumerate(photos):
                path = SEED / photo
                if path.exists():
                    data = check(SimpleUploadedFile(photo, path.read_bytes(), content_type="image/jpeg"))
                    media = PostMedia(post=post, kind=data["kind"], name=data["name"], content_type=data["content_type"], size=data["size"],
                                      width=data.get("width"), height=data.get("height"), order=order)
                    media.file.save(data["name"], data["content"], save=False)
                    media.save()
            for liker in (main, u("godfrey.lyimo@example.com"), u("salim.abdallah@example.com")):
                if liker and liker != author:
                    Like.objects.get_or_create(post=post, user=liker)
            Post.objects.filter(pk=post.pk).update(like_count=post.likes.count())
        first = Post.objects.filter(author__email="neema.mushi@example.com").first()
        if first and u("godfrey.lyimo@example.com"):
            Comment.objects.create(post=first, author=u("godfrey.lyimo@example.com"), body="Great photos. Sorry I missed it this year.")
            Post.objects.filter(pk=first.pk).update(comment_count=F("comment_count") + 1)
