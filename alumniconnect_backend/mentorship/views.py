from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Max, Min, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User
from alumniconnect.branding import build_pdf, build_workbook, pdf_table, pdf_title, styles
from alumniconnect.queries import keep, match_list, match_words
from dashboard.access import excel, pdf
from mentoring.models import MentorOffer, MentorRequest
from scheduling.forms import SessionForm, read_slots
from scheduling.models import KINDS, Session
from scheduling.services import cancel_session, save_session, send_invites, session_rows

PROGRAMME_KINDS = [(k, label) for k, label in KINDS if k != "interview"]


def is_mentor(user):
    return user.is_superuser or getattr(getattr(user, "profile", None), "mentors", False) or MentorOffer.objects.filter(mentor=user).exists()


def _guard(request):
    if not is_mentor(request.user):
        return render(request, "portal_switch.html", {"nav_key": "mentorship", "what": "mentoring", "title": "Mentorship",
                                                      "text": "Offer mentoring to see the people you mentor and plan programmes, webinars and trainings for them."})
    return None


def _mentees(user):
    """People the mentor accepted, newest first, with their topics."""
    rows = (MentorRequest.objects.filter(mentor=user, status="accepted")
            .values("mentee").annotate(since=Min("answered_at"), last=Max("created_at"), n=Count("id")).order_by("-last"))
    people = {u.pk: u for u in User.objects.filter(pk__in=[r["mentee"] for r in rows]).select_related("profile__olevel_school", "profile__alevel_school")}
    topics = {}
    for mentee, topic in MentorRequest.objects.filter(mentor=user, status="accepted").exclude(topic="").values_list("mentee", "topic"):
        topics.setdefault(mentee, [])
        if topic not in topics[mentee]:
            topics[mentee].append(topic)
    out = []
    for r in rows:
        person = people.get(r["mentee"])
        if person and person.is_active:
            person.since, person.topics = r["since"], topics.get(person.pk, [])
            out.append(person)
    return out


def _mine(request, pk):
    session = get_object_or_404(Session, pk=pk, job__isnull=True)
    if session.owner_id != request.user.pk and not request.user.is_superuser:
        raise Http404()
    return session


# ─────────────────────────────────────────────────────────────
# MENTORSHIP HOME
# ─────────────────────────────────────────────────────────────
def home(request):
    blocked = _guard(request)
    if blocked:
        return blocked
    user = request.user
    mentees = _mentees(user)
    now = timezone.now()
    q = request.GET.get("q", "").strip()[:80]
    programmes = (Session.objects.filter(owner=user, job__isnull=True)
                  .annotate(n=Count("invites", distinct=True), going=Count("invites", filter=Q(invites__status="accepted"), distinct=True),
                            first=Min("slots__starts_at"), last_at=Max("slots__ends_at"))
                  .order_by("-created_at"))
    waiting = MentorRequest.objects.filter(mentor=user, status="pending").select_related("mentee").order_by("-created_at")[:6]
    stats = {
        "mentees": len(mentees),
        "waiting": MentorRequest.objects.filter(mentor=user, status="pending").count(),
        "upcoming": sum(1 for p in programmes if not p.cancelled_at and p.last_at and p.last_at >= now),
        "going": sum(p.going for p in programmes if not p.cancelled_at),
    }
    found = Paginator(match_list(mentees, q, lambda m: f"{m.get_full_name()} {' '.join(m.topics)}"), 15).get_page(request.GET.get("mpage"))
    plans = Paginator(match_words(programmes, q, "title"), 10).get_page(request.GET.get("ppage"))
    return render(request, "mentorship_home.html", {"mentees": found, "programmes": plans, "q": q, "keep": keep(q=q), "waiting": waiting, "stats": stats,
                                                    "offer": MentorOffer.objects.filter(mentor=user).first(), "now": now, "nav_key": "mentorship"})


def mentees_export(request, kind):
    blocked = _guard(request)
    if blocked:
        return blocked
    mentees = _mentees(request.user)
    headers = ["Name", "Member ID", "Email", "Phone", "School and class", "Topics", "Mentoring since"]
    data = [[m.get_full_name(), m.profile.member_id or "", m.email, m.phone, m.profile.class_label, ", ".join(m.topics),
             timezone.localtime(m.since).strftime("%d %b %Y") if m.since else ""] for m in mentees]
    title = "My mentees"
    if kind == "excel":
        return excel(build_workbook("Mentees", headers, data, notes=[f"Mentor: {request.user.get_full_name()}"]), f"{title}.xlsx")
    if kind != "pdf":
        raise Http404()
    story = pdf_title(title, f"{request.user.get_full_name()}. {len(data)} mentee{'s' if len(data) != 1 else ''}.")
    story.append(pdf_table([headers] + [[str(v) for v in r] for r in data], [110, 70, 150, 85, 150, 130, 75], styles()))
    return pdf(build_pdf(title, story, wide=True), f"{title}.pdf")


# ─────────────────────────────────────────────────────────────
# PROGRAMMES, WEBINARS AND TRAININGS
# ─────────────────────────────────────────────────────────────
def programme_form(request, pk=None):
    blocked = _guard(request)
    if blocked:
        return blocked
    session = _mine(request, pk) if pk else None
    if session and session.cancelled_at:
        raise Http404()
    form = SessionForm(request.POST or None, instance=session, kinds=PROGRAMME_KINDS)
    slot_error = ""
    if request.method == "POST":
        slots, slot_error = read_slots(request.POST)
        if form.is_valid() and not slot_error:
            obj = save_session(form, slots, request.user, form.cleaned_data["kind"])
            messages.success(request, "Saved. Choose who to invite below." if not session else "Saved.")
            return redirect("mentorship:programme", pk=obj.pk)
    rows = [(timezone.localtime(s.starts_at), timezone.localtime(s.ends_at), s.capacity) for s in session.slots.all()] if session else []
    return render(request, "mentorship_form.html", {"form": form, "session": session, "slot_rows": rows, "slot_error": slot_error, "nav_key": "mentorship"})


def programme(request, pk):
    session = _mine(request, pk)
    export_kind = request.GET.get("export")
    if export_kind in ("excel", "pdf"):
        headers, data = session_rows(session)
        title = f"{session.title} attendance"
        if export_kind == "excel":
            return excel(build_workbook("Attendance", headers, data, notes=[session.title, session.get_kind_display()]), f"{title}.xlsx")
        where = session.meeting_link if session.is_online else session.venue
        story = pdf_title(title, f"{session.get_kind_display()}. {session.get_mode_display()}: {where}.") + [pdf_table([headers] + data, [130, 70, 150, 90, 100, 150], styles())]
        return pdf(build_pdf(title, story, wide=True), f"{title}.pdf")
    invites = list(session.invites.select_related("user__profile", "slot"))
    invited = {i.user_id for i in invites}
    candidates = [m for m in _mentees(session.owner) if m.pk not in invited]
    return render(request, "mentorship_programme.html", {"session": session, "invites": invites, "slots": session.slots_with_counts(),
                                                         "candidates": candidates, "nav_key": "mentorship"})


@require_POST
def invite(request, pk):
    session = _mine(request, pk)
    if session.cancelled_at:
        raise Http404()
    allowed = {m.pk: m for m in _mentees(session.owner)}
    users = [allowed[int(i)] for i in request.POST.getlist("ids") if i.isdigit() and int(i) in allowed]
    if not users:
        messages.error(request, "Choose at least one person.")
        return redirect("mentorship:programme", pk=pk)
    sent = send_invites(session, users, session.owner, (request.POST.get("message") or "").strip()[:800])
    messages.success(request, f"Invitation sent to {sent} {'person' if sent == 1 else 'people'}." if sent else "They were already invited.")
    return redirect("mentorship:programme", pk=pk)


@require_POST
def add_mentee(request):
    """A mentor asks a member to become their mentee; the member says yes or no."""
    from portal.views_mentoring import add_mentee as ask

    blocked = _guard(request)
    if blocked:
        return blocked
    raw = request.POST.get("member", "")
    person = User.objects.filter(public_id=raw, is_active=True, profile__member_id__isnull=False).first() if _uuid(raw) else None
    if person is None:
        messages.error(request, "Choose a member.")
        return redirect("mentorship:home")
    done, message = ask(request.user, person, request.POST.get("message"))
    (messages.success if done else messages.error)(request, message)
    return redirect("mentorship:home")


def _uuid(value):
    import uuid

    try:
        uuid.UUID(str(value))
        return True
    except ValueError:
        return False


@require_POST
def cancel(request, pk):
    session = _mine(request, pk)
    if not session.cancelled_at:
        cancel_session(session, request.user)
        messages.success(request, f"{session.title} is cancelled and everyone invited is told.")
    return redirect("mentorship:programme", pk=pk)


@require_POST
def delete(request, pk):
    session = _mine(request, pk)
    if not session.cancelled_at:
        cancel_session(session, request.user)
    title = session.title
    session.delete()
    messages.success(request, f"{title} is deleted.")
    return redirect("mentorship:home")
