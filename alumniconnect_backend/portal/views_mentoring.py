from django import forms
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User
from alumniconnect.queries import keep, match_words
from alumniconnect.ratelimit import over_limit
from mentoring.models import MentorOffer, MentorRequest, other_side
from messaging.models import Conversation, Message
from messaging.services import send_note
from notifications.models import notify
from tastes import services as tastes
from profiles.models import Profile

TABS = [("find", "Find a mentor"), ("sessions", "My sessions"), ("offer", "Offer mentoring")]


def mentoring(request):
    user = request.user
    q = request.GET.get("q", "").strip()[:80]
    topic = request.GET.get("topic", "").strip()[:60]
    offers = MentorOffer.objects.filter(is_open=True, mentor__is_active=True).exclude(mentor=user).select_related(
        "mentor__profile__olevel_school", "mentor__profile__alevel_school")
    topics = sorted({t for o in offers for t in o.topic_list}, key=str.lower)[:12]
    if q:
        offers = offers.filter(Q(mentor__first_name__icontains=q) | Q(mentor__last_name__icontains=q) | Q(topics__icontains=q) | Q(about__icontains=q))
    if topic:
        offers = offers.filter(topics__icontains=topic)
    page = Paginator(offers.order_by("mentor__first_name", "mentor__last_name"), 18).get_page(request.GET.get("page"))
    offers = list(page.object_list)
    asked = set(MentorRequest.objects.filter(mentee=user, status__in=["pending", "accepted"]).values_list("mentor_id", flat=True))
    for o in offers:
        o.asked = o.mentor_id in asked
    return render(request, "portal_mentoring.html", {"offers": offers, "topics": topics, "q": q, "topic": topic, "tab": "find", "tabs": TABS,
                                                     "focus": request.GET.get("mentor", ""), "nav_key": "mentoring",
                                                     "page": page, "keep": _keep(request)})


def _keep(request):
    """The current filters, so page links keep them."""
    g = request.GET.copy()
    g.pop("page", None)
    return g.urlencode()


def ask_mentor(user, mentor, message, topic):
    """Sends a mentoring request. Returns (ok, message). Used by the portal and the apps."""
    text, topic = (message or "").strip()[:800], (topic or "").strip()[:60]
    if not text:
        return False, "Write a short message so the mentor knows how to help."
    if MentorRequest.objects.filter(mentor=mentor, mentee=user, status="pending").exists():
        return True, f"You already asked {mentor.first_name}. You will hear back soon."
    if over_limit(f"mentor:{user.pk}", 10, 86400):
        return False, "You have sent many requests today. Please try again tomorrow."
    MentorRequest.objects.create(mentor=mentor, mentee=user, topic=topic, message=text)
    tastes.learn(user, tastes.topics_of(f"{topic} {text} {getattr(getattr(mentor, 'mentor_offer', None), 'about', '')}"), "mentoring")
    send_note(user, mentor, f"I asked you for mentoring{f' on {topic}' if topic else ''}.\n\n{text}")
    notify(mentor, "mentoring", f"{user} asked you for mentoring{f' on {topic}' if topic else ''}.", reverse("portal:mentoring_sessions"), actor=user,
           email_subject=f"{user} asked you for mentoring", button="Reply", email_lines=[f"{user} asked you for mentoring.", text])
    return True, f"Your request is sent to {mentor.first_name}."


@require_POST
def ask(request, public_id):
    mentor = get_object_or_404(User, public_id=public_id, is_active=True, mentor_offer__is_open=True)
    if mentor == request.user:
        raise Http404()
    done, message = ask_mentor(request.user, mentor, request.POST.get("message"), request.POST.get("topic"))
    (messages.success if done else messages.error)(request, message)
    return redirect("portal:mentoring_sessions")


def sessions(request):
    user = request.user
    q = request.GET.get("q", "").strip()[:80]
    received = Paginator(requests_received(user, q), 15).get_page(request.GET.get("rpage"))
    sent = Paginator(requests_sent(user, q), 15).get_page(request.GET.get("spage"))
    for r in [*received.object_list, *sent.object_list]:
        r.other = other_side(r, user)
    return render(request, "portal_sessions.html", {"received": received, "sent": sent, "q": q, "keep": keep(q=q), "tab": "sessions", "tabs": TABS,
                                                    "nav_key": "mentoring"})


RELATED = ("mentee__profile__olevel_school", "mentee__profile__alevel_school", "mentor__profile__olevel_school", "mentor__profile__alevel_school")
NAMES = ("mentee__first_name", "mentee__last_name", "mentor__first_name", "mentor__last_name", "topic", "message")


def requests_received(user, q=""):
    """Requests waiting for this member to answer: members asking them to mentor, and mentors asking to add them."""
    qs = MentorRequest.objects.filter(Q(mentor=user, from_mentor=False) | Q(mentee=user, from_mentor=True))
    return match_words(qs, q, *NAMES).select_related(*RELATED).order_by("-created_at", "-pk")


def requests_sent(user, q=""):
    qs = MentorRequest.objects.filter(Q(mentee=user, from_mentor=False) | Q(mentor=user, from_mentor=True))
    return match_words(qs, q, *NAMES).select_related(*RELATED).order_by("-created_at", "-pk")


def received_by(user):
    return Q(mentor=user, from_mentor=False) | Q(mentee=user, from_mentor=True)


def sent_by(user):
    return Q(mentee=user, from_mentor=False) | Q(mentor=user, from_mentor=True)


def add_mentee(mentor, mentee, message):
    """A mentor asks a member to become their mentee. The member says yes or no."""
    from network.models import Block

    text = (message or "").strip()[:800]
    if mentee.pk == mentor.pk:
        return False, "That is you."
    if Block.between(mentor, mentee):
        return False, "You cannot add this member."
    if over_limit(f"mentee-add:{mentor.pk}", 20, 86400):
        return False, "You have asked many members today. Please try again tomorrow."
    if MentorRequest.objects.filter(mentor=mentor, mentee=mentee, status__in=["pending", "accepted"]).exists():
        return False, f"{mentee.first_name} is already your mentee or has a request waiting."
    MentorRequest.objects.create(mentor=mentor, mentee=mentee, from_mentor=True, message=text or f"I would like to mentor you, {mentee.first_name}.")
    notify(mentee, "mentoring", f"{mentor} would like to mentor you.", reverse("portal:mentoring_sessions"), actor=mentor,
           email_subject=f"{mentor} would like to mentor you", button="See the request")
    return True, f"Sent. {mentee.first_name} becomes your mentee after saying yes."


def answer_request(req, by, action, reply):
    """The member the request went to says yes or no. By is that member."""
    mentor = req.mentor
    req.status = "accepted" if action == "accept" else "declined"
    req.reply = (reply or "").strip()[:300]
    req.answered_at = timezone.now()
    req.save(update_fields=["status", "reply", "answered_at"])
    if req.from_mentor:
        if action == "accept":
            conv = Conversation.start(mentor, req.mentee)
            msg = Message.objects.create(conversation=conv, sender=req.mentee, body=req.reply or f"Thank you {mentor.first_name}, I would be glad to learn from you.")
            Conversation.objects.filter(pk=conv.pk).update(last_at=msg.created_at)
            notify(mentor, "mentoring", f"{req.mentee} is now your mentee.", reverse("messaging:thread", args=[req.mentee.public_id]), actor=req.mentee)
            return f"{mentor.first_name} is now your mentor. A conversation is open in Messages."
        notify(mentor, "mentoring", f"{req.mentee} said no to mentoring for now.", reverse("mentorship:home"), actor=req.mentee)
        return "Declined."
    if action == "accept":
        conv = Conversation.start(mentor, req.mentee)
        msg = Message.objects.create(conversation=conv, sender=mentor, body=req.reply or f"Hello {req.mentee.first_name}, happy to help. Let us talk here.")
        Conversation.objects.filter(pk=conv.pk).update(last_at=msg.created_at)
        notify(req.mentee, "mentoring", f"{mentor} accepted your mentoring request.", reverse("messaging:thread", args=[mentor.public_id]), actor=mentor,
               email_subject=f"{mentor} accepted your mentoring request", button="Open messages")
        return "Accepted. A conversation is open in Messages."
    notify(req.mentee, "mentoring", f"{mentor} cannot take your mentoring request right now.", reverse("portal:mentoring"), actor=mentor)
    return "Request declined."


def stop_mentoring(user):
    MentorOffer.objects.filter(mentor=user).delete()
    Profile.objects.filter(user=user).update(mentors=False)
    for r in MentorRequest.objects.filter(mentor=user, status="pending").select_related("mentee"):
        r.status = "cancelled"
        r.save(update_fields=["status"])
        notify(r.mentee, "mentoring", f"{user} is no longer taking mentees.", reverse("portal:mentoring"), actor=user)


@require_POST
def answer(request, pk, action):
    req = get_object_or_404(MentorRequest.objects.select_related("mentee", "mentor").filter(received_by(request.user)), pk=pk, status="pending")
    if action not in ("accept", "decline"):
        raise Http404()
    message = answer_request(req, request.user, action, request.POST.get("reply"))
    messages.success(request, message)
    return redirect("portal:mentoring_sessions")


@require_POST
def withdraw(request, pk):
    req = get_object_or_404(MentorRequest.objects.filter(sent_by(request.user)), pk=pk, status="pending")
    req.status = "cancelled"
    req.save(update_fields=["status"])
    messages.success(request, "Request withdrawn.")
    return redirect("portal:mentoring_sessions")


class OfferForm(forms.ModelForm):
    class Meta:
        model = MentorOffer
        fields = ["topics", "about", "mode", "available", "places", "is_open"]
        widgets = {"about": forms.Textarea(attrs={"rows": 4})}
        labels = {"topics": "Topics", "about": "What you can help with"}

    def clean_places(self):
        places = self.cleaned_data["places"]
        if not 1 <= places <= 20:
            raise forms.ValidationError("Choose between 1 and 20.")
        return places


def offer(request):
    user = request.user
    if not user.profile.mentors:
        return render(request, "portal_switch.html", {"nav_key": "mentoring", "what": "mentoring", "title": "Offer mentoring", "tabs": TABS, "tab": "offer",
                                                      "text": "Turn on mentoring to help students and younger graduates from our schools."})
    instance = MentorOffer.objects.filter(mentor=user).first()
    form = OfferForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.mentor = user
        obj.save()
        messages.success(request, "Your mentoring offer is saved.")
        return redirect("portal:mentor_offer")
    return render(request, "portal_offer.html", {"form": form, "offer": instance, "tab": "offer", "tabs": TABS, "nav_key": "mentoring"})


@require_POST
def offer_stop(request):
    """Stops mentoring: the offer is removed and new requests close. People already mentored keep their conversations."""
    stop_mentoring(request.user)
    messages.success(request, "You stopped mentoring. You can offer it again any time.")
    return redirect("portal:mentoring")


@require_POST
def switch_on(request, what):
    """One tap to turn on job posting or mentoring from the page that needs it."""
    field = {"jobs": "posts_jobs", "mentoring": "mentors"}.get(what)
    if not field:
        raise Http404()
    Profile.objects.filter(user=request.user).update(**{field: True})
    messages.success(request, "Turned on. You can switch it off any time in Settings.")
    return redirect("portal:job_new" if what == "jobs" else "portal:mentor_offer")
