from django.db.models import Count, Max, Min, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view

from accounts.models import User
from alumniconnect.queries import match_list, match_words
from assessments.models import TestInvite
from assessments.services import ensure_answers, finish_test, save_answers, start_test
from eventdesk.views import _events as organiser_events, _summary, organises
from events.models import Event
from mentoring.models import MentorOffer, MentorRequest, other_side
from mentorship.views import PROGRAMME_KINDS, _mentees, is_mentor
from portal.views_mentoring import (OfferForm, add_mentee, answer_request, ask_mentor, received_by, requests_received, requests_sent, sent_by,
                                    stop_mentoring)
from profiles.models import Profile
from scheduling.forms import SessionForm, read_slots
from scheduling.models import Invite, Session
from scheduling.services import cancel_session, respond_invite, save_session, send_invites
from scheduling.views import search_invites, search_tests

from . import serial
from .base import fail, form_fail, ok, page_of
from .views_jobs import _session_payload, _slot_post


# ─────────────────────────────────────────────────────────────
# MY INVITATIONS AND TESTS
# ─────────────────────────────────────────────────────────────
@api_view(["GET"])
def invites(request):
    """Invitations to interviews and programmes, or with ?kind=tests the tests you are asked to take. Twenty a page."""
    user = request.user
    if request.query_params.get("kind") == "tests":
        page, meta = page_of(request, search_tests(TestInvite.objects.filter(user=user), request.query_params.get("q", "")).select_related("test__owner__profile", "test__job").order_by("-created_at", "-pk"))
        return ok({"tests": [{"id": t.pk, "status": t.status, "title": t.test.title, "minutes": t.test.minutes, "from": serial.person(request, t.test.owner),
                              "job": t.test.job.title if t.test.job_id else "", "closes_at": serial.stamp(t.test.closes_at)} for t in page.object_list], **meta})
    page, meta = page_of(request, search_invites(Invite.objects.filter(user=user), request.query_params.get("q", "")).select_related("session__owner__profile", "session__job", "slot").order_by("-created_at", "-pk"))
    return ok({
        "invitations": [{"id": i.pk, "status": "cancelled" if i.session.cancelled_at else i.status, "session": serial.session(request, i.session, user, i.status == "accepted"),
                         "slot": serial.slot(i.slot, 0) if i.slot_id else None} for i in page.object_list], **meta,
    })


@api_view(["GET", "POST"])
def invite(request, pk):
    item = get_object_or_404(Invite.objects.select_related("session__owner__profile", "session__job", "slot"), pk=pk, user=request.user)
    if request.method == "POST":
        done, message = respond_invite(item, request.user, str(request.data.get("answer", "")), request.data.get("slot"))
        if not done:
            return fail(message)
        item.refresh_from_db()
    s = item.session
    return ok({"id": item.pk, "status": "cancelled" if s.cancelled_at else item.status, "message": item.message,
               "session": serial.session(request, s, request.user, item.status == "accepted"),
               "slot": serial.slot(item.slot, 0) if item.slot_id else None,
               "slots": [serial.slot(x) for x in s.slots_with_counts() if x.starts_at >= timezone.now()]},
              message if request.method == "POST" else "")


def _test_invite(request, pk):
    return get_object_or_404(TestInvite.objects.select_related("test__owner__profile", "test__job"), pk=pk, user=request.user)


def _test_state(request, item):
    t = item.test
    data = {"id": item.pk, "status": item.status, "title": t.title, "instructions": t.instructions, "minutes": t.minutes,
            "closes_at": serial.stamp(t.closes_at), "closed": t.is_closed, "from": serial.person(request, t.owner), "count": t.questions.count()}
    if item.status == "started":
        ensure_answers(item)
        answers = {a.question_id: a for a in item.answers.all()}
        data["seconds_left"] = item.time_left()
        data["questions"] = [{"id": q.pk, "kind": q.kind, "text": q.text, "choices": q.choices, "points": q.points,
                              "chosen": answers[q.pk].choice if q.pk in answers else None, "written": answers[q.pk].text if q.pk in answers else ""}
                             for q in t.questions.all()]
    return data


@api_view(["GET"])
def test(request, pk):
    item = _test_invite(request, pk)
    if item.status == "started" and item.time_left() <= 0:
        finish_test(item)
    return ok({"test": _test_state(request, item)})


@api_view(["POST"])
def test_start(request, pk):
    item = _test_invite(request, pk)
    if item.test.is_closed:
        return fail("This test is closed.")
    start_test(item)
    item.refresh_from_db()
    return ok({"test": _test_state(request, item)})


@api_view(["POST"])
def test_answers(request, pk):
    """Answers come as {"answers": {"<question id>": choice number or text}, "finish": true|false}."""
    item = _test_invite(request, pk)
    if item.status != "started":
        return fail("This test is not open.", 409)
    raw = request.data.get("answers") if isinstance(request.data.get("answers"), dict) else {}
    late = save_answers(item, {f"q{k}": v for k, v in raw.items()})
    if request.data.get("finish") in (True, "true", "1", 1) or late or item.time_left() <= 0:
        finish_test(item)
        return ok({"status": "submitted"}, "Your answers are sent.")
    return ok({"status": "started", "seconds_left": item.time_left()})


# ─────────────────────────────────────────────────────────────
# MENTORING
# ─────────────────────────────────────────────────────────────
def _offer(request, o):
    return {"mentor": serial.person(request, o.mentor), "topics": o.topic_list, "about": o.about, "mode": o.mode, "mode_label": o.get_mode_display(),
            "available": o.available, "places": o.places, "open": o.is_open}


@api_view(["GET"])
def mentors(request):
    user = request.user
    q = (request.query_params.get("q") or "").strip()[:80]
    topic = (request.query_params.get("topic") or "").strip()[:60]
    qs = MentorOffer.objects.filter(is_open=True, mentor__is_active=True).exclude(mentor=user).select_related("mentor__profile__olevel_school", "mentor__profile__alevel_school")
    topics = sorted({t for o in qs for t in o.topic_list}, key=str.lower)[:16]
    if q:
        qs = qs.filter(Q(mentor__first_name__icontains=q) | Q(mentor__last_name__icontains=q) | Q(topics__icontains=q) | Q(about__icontains=q))
    if topic:
        qs = qs.filter(topics__icontains=topic)
    asked = set(MentorRequest.objects.filter(mentee=user, status__in=["pending", "accepted"]).values_list("mentor_id", flat=True))
    page, meta = page_of(request, qs.order_by("mentor__first_name", "mentor__last_name"), 20)
    return ok({"mentors": [{**_offer(request, o), "asked": o.mentor_id in asked} for o in page], "topics": topics, **meta})


@api_view(["POST"])
def mentor_ask(request, public_id):
    mentor = get_object_or_404(User, public_id=public_id, is_active=True, mentor_offer__is_open=True)
    if mentor.pk == request.user.pk:
        return fail("That is your own offer.")
    done, message = ask_mentor(request.user, mentor, request.data.get("message"), request.data.get("topic"))
    return ok(message=message) if done else fail(message)


def _req(request, r, other):
    return {"id": r.pk, "status": r.status, "topic": r.topic, "message": r.message, "reply": r.reply, "from_mentor": r.from_mentor,
            "created_at": serial.stamp(r.created_at), "member": serial.person(request, other)}


@api_view(["GET"])
def mentoring_requests(request):
    """Requests sent to you (?side=received) or by you (?side=sent), twenty a page."""
    user = request.user
    if request.query_params.get("side") == "sent":
        page, meta = page_of(request, requests_sent(user, request.query_params.get("q", "")))
        return ok({"sent": [_req(request, r, other_side(r, user)) for r in page.object_list], **meta})
    page, meta = page_of(request, requests_received(user, request.query_params.get("q", "")))
    return ok({"received": [_req(request, r, other_side(r, user)) for r in page.object_list], "mentors": user.profile.mentors, **meta})


@api_view(["POST"])
def mentoring_answer(request, pk, action):
    if action not in ("accept", "decline"):
        return fail("That action is not known.", 404)
    r = get_object_or_404(MentorRequest.objects.select_related("mentee", "mentor").filter(received_by(request.user)), pk=pk, status="pending")
    return ok(message=answer_request(r, request.user, action, request.data.get("reply")))


@api_view(["POST"])
def mentee_add(request):
    """A mentor asks a member to become their mentee."""
    from mentorship.views import is_mentor

    if not is_mentor(request.user):
        return fail("Offer mentoring first.", 403)
    person = get_object_or_404(User, public_id=_uuid_or_none(request.data.get("member")), is_active=True, profile__member_id__isnull=False)
    done, message = add_mentee(request.user, person, request.data.get("message"))
    return ok(message=message) if done else fail(message)


def _uuid_or_none(value):
    import uuid

    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None


@api_view(["POST"])
def mentoring_withdraw(request, pk):
    r = get_object_or_404(MentorRequest.objects.filter(sent_by(request.user)), pk=pk, status="pending")
    r.status = "cancelled"
    r.save(update_fields=["status"])
    return ok(message="Request withdrawn.")


@api_view(["GET", "POST", "DELETE"])
def mentor_offer(request):
    user = request.user
    if request.method == "DELETE":
        stop_mentoring(user)
        return ok(message="You stopped mentoring. You can offer it again any time.")
    instance = MentorOffer.objects.filter(mentor=user).first()
    if request.method == "POST":
        if not user.profile.mentors:
            Profile.objects.filter(user=user).update(mentors=True)
        form = OfferForm(request.data, instance=instance)
        if not form.is_valid():
            return form_fail(form)
        obj = form.save(commit=False)
        obj.mentor = user
        obj.save()
        return ok({"offer": _offer(request, obj)}, "Your mentoring offer is saved.")
    return ok({"offer": _offer(request, instance) if instance else None, "mentors": user.profile.mentors})


@api_view(["POST"])
def switch_on(request, what):
    field = {"jobs": "posts_jobs", "mentoring": "mentors"}.get(what)
    if not field:
        return fail("Not found.", 404)
    Profile.objects.filter(user=request.user).update(**{field: True})
    return ok(message="Turned on. You can switch it off any time in Settings.")


# ─────────────────────────────────────────────────────────────
# MENTORSHIP WORKSPACE
# ─────────────────────────────────────────────────────────────
def _mine_programme(request, pk):
    s = get_object_or_404(Session.objects.select_related("owner__profile"), pk=pk, job__isnull=True)
    return s if s.owner_id == request.user.pk or request.user.is_superuser else None


@api_view(["GET"])
def mentorship(request):
    user = request.user
    if not is_mentor(user):
        return fail("Offer mentoring to plan programmes for the people you mentor.", 403)
    now = timezone.now()
    view = request.query_params.get("view", "")
    if view == "programmes":
        page, meta = page_of(request, match_words(Session.objects.filter(owner=user, job__isnull=True), request.query_params.get("q", ""), "title").select_related("owner__profile")
                             .annotate(n=Count("invites", distinct=True), going=Count("invites", filter=Q(invites__status="accepted"), distinct=True),
                                       first=Min("slots__starts_at"), last_at=Max("slots__ends_at")).order_by("-created_at", "-pk"))
        return ok({"programmes": [{**serial.session(request, p, user), "invited": p.n, "booked": p.going, "first": serial.stamp(p.first),
                                   "upcoming": bool(p.last_at and p.last_at >= now and not p.cancelled_at)} for p in page.object_list], **meta})
    page, meta = page_of(request, match_list(_mentees(user), request.query_params.get("q", ""), lambda m: f"{m.get_full_name()} {' '.join(m.topics)}"))
    programmes = Session.objects.filter(owner=user, job__isnull=True)
    return ok({
        **meta,
        "mentees": [{**serial.person(request, m), "topics": m.topics, "since": serial.stamp(m.since)} for m in page.object_list],
        "waiting": MentorRequest.objects.filter(mentor=user, status="pending").count(),
        "programme_count": programmes.count(),
        "kinds": [{"key": k, "label": label} for k, label in PROGRAMME_KINDS],
        "reports": {"pdf": "/portal/mentorship/mentees.pdf", "excel": "/portal/mentorship/mentees.excel"},
    })


@api_view(["POST"])
def programme_save(request, pk=None):
    if not is_mentor(request.user):
        return fail("Offer mentoring to plan programmes.", 403)
    s = _mine_programme(request, pk) if pk else None
    if pk and (s is None or s.cancelled_at):
        return fail("Not found.", 404)
    form = SessionForm(request.data, instance=s, kinds=PROGRAMME_KINDS)
    slots, slot_error = read_slots(_slot_post(request.data))
    if not form.is_valid():
        return form_fail(form)
    if slot_error:
        return fail(slot_error, fields={"slots": [slot_error]})
    obj = save_session(form, slots, s.owner if s else request.user, form.cleaned_data["kind"])
    return ok(_programme_payload(request, obj), "Saved.", 200 if s else 201)


def _programme_payload(request, s):
    data = _session_payload(request, s)
    invited = {i.user_id for i in s.invites.all()}
    data["candidates"] = [serial.person(request, m) for m in _mentees(s.owner) if m.pk not in invited]
    return data


@api_view(["GET", "DELETE"])
def programme(request, pk):
    s = _mine_programme(request, pk)
    if s is None:
        return fail("Not found.", 404)
    if request.method == "DELETE":
        if not s.cancelled_at:
            cancel_session(s, request.user)
        s.delete()
        return ok(message="Deleted.")
    return ok(_programme_payload(request, s))


@api_view(["POST"])
def programme_invite(request, pk):
    s = _mine_programme(request, pk)
    if s is None or s.cancelled_at:
        return fail("Not found.", 404)
    allowed = {str(m.public_id): m for m in _mentees(s.owner)}
    ids = request.data.get("ids") if isinstance(request.data.get("ids"), list) else []
    users = [allowed[str(i)] for i in ids if str(i) in allowed]
    if not users:
        return fail("Choose at least one person you mentor.")
    sent = send_invites(s, users, s.owner, str(request.data.get("message", "")).strip()[:800])
    return ok({"sent": sent}, f"Invitation sent to {sent} {'person' if sent == 1 else 'people'}." if sent else "They were already invited.")


@api_view(["POST"])
def programme_cancel(request, pk):
    s = _mine_programme(request, pk)
    if s is None:
        return fail("Not found.", 404)
    if not s.cancelled_at:
        cancel_session(s, request.user)
    return ok(message=f"{s.title} is cancelled and everyone invited is told.")


# ─────────────────────────────────────────────────────────────
# EVENT MANAGEMENT
# ─────────────────────────────────────────────────────────────
@api_view(["GET"])
def eventdesk(request):
    if not organises(request.user):
        return ok({"events": [], "totals": None})
    events = list(organiser_events(request.user))
    page, meta = page_of(request, match_list(events, request.query_params.get("q", ""), lambda e: f"{e.title} {e.place}"))
    return ok({
        **meta,
        "events": [{**serial.event(request, e, e.people or 0), "registrations": e.regs, "paid": e.paid or 0, "waiting": e.owed or 0} for e in page.object_list],
        "totals": {"events": len(events), "upcoming": sum(1 for e in events if e.status in ("published", "pending") and e.is_upcoming),
                   "people": sum(e.people or 0 for e in events), "paid": sum(e.paid or 0 for e in events), "waiting": sum(e.owed or 0 for e in events)},
        "reports": {"pdf": "/portal/event-management/report.pdf", "excel": "/portal/event-management/report.excel"},
    })


@api_view(["GET"])
def eventdesk_event(request, slug):
    qs = Event.objects.select_related("event_type")
    if not request.user.is_superuser:
        qs = qs.filter(created_by=request.user)
    e = get_object_or_404(qs, slug=slug)
    s = _summary(e)
    if s["expected"]:
        s["collected_pct"] = min(100, round(s["paid"] * 100 / s["expected"]))
    base = f"/portal/event-management/{e.slug}/"
    reports = {"people_pdf": base + "people.pdf", "people_excel": base + "people.excel"}
    if e.is_paid:
        reports.update({"payments_pdf": base + "payments.pdf", "payments_excel": base + "payments.excel"})
    return ok({"event": serial.event(request, e, s["people"]), "summary": s, "reports": reports})
