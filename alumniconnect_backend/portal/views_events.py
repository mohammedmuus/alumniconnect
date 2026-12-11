import io
from datetime import timedelta, timezone as dt_timezone

import qrcode
from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Sum
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from alumniconnect.queries import keep, match_words
from alumniconnect.ratelimit import over_limit
from dashboard.forms import EventForm
from events.checkin import ticket_url
from events.followup import thank
from events.models import PAY_WHEN, Event, EventType, Registration
from events.notify import event_created, registration_received, remind_reps
from feed.services import share_event
from giving import azampay, selcom
from giving.models import MNO_PROVIDERS, Payment
from giving.services import settle_payment, start_selcom
from network.models import Connection
from notifications.models import notify
from tastes import services as tastes
from siteconfig.models import SiteSettings

TABS = [("upcoming", "Upcoming"), ("going", "Going"), ("past", "Past"), ("mine", "My events")]
EVENT_PAGE = 20
PAYMENT_FIELDS = ("fee", "payment_mode", "pay_when", "organiser_name", "organiser_network", "organiser_number")


def _with_going(qs):
    return qs.select_related("event_type").annotate(going=Sum("registrations__people", filter=~Q(registrations__payment_status="failed")))


def _listing(user, tab):
    now = timezone.now()
    live = Event.objects.filter(status="published")
    if tab == "going":
        ids = Registration.objects.filter(user=user).exclude(payment_status="failed").values_list("event_id", flat=True)
        return _with_going(live.filter(pk__in=ids).filter(starts_at__gte=now - timedelta(hours=12))).order_by("starts_at")
    if tab == "past":
        return _with_going(live.filter(starts_at__lt=now)).order_by("-starts_at")
    if tab == "mine":
        return _with_going(Event.objects.filter(created_by=user)).order_by("-starts_at")
    return _with_going(live.filter(Q(starts_at__gte=now) | Q(ends_at__gte=now))).order_by("starts_at")


def search_events(qs, q):
    return match_words(qs, q, "title", "place", "event_type__name")


def _visible(user, slug):
    return get_object_or_404(Event.objects.select_related("event_type", "created_by__profile"), Q(status="published") | Q(created_by=user), slug=slug)


# ─────────────────────────────────────────────────────────────
# LIST AND DETAIL
# The list sits on the left and the chosen event on the right.
# On a phone the list and the event are separate pages.
# ─────────────────────────────────────────────────────────────
def events(request, slug=None):
    user = request.user
    tab = request.GET.get("tab", "upcoming")
    tab = tab if tab in dict(TABS) else "upcoming"
    q = request.GET.get("q", "").strip()[:80]
    page = Paginator(search_events(_listing(user, tab), q), EVENT_PAGE).get_page(request.GET.get("page"))
    items = list(page.object_list)
    selected = _visible(user, slug) if slug else (items[0] if items else None)
    context = {"items": items, "page": page, "keep": keep(tab=tab, q=q), "q": q, "tab": tab, "tabs": TABS, "selected": selected, "detail": bool(slug), "nav_key": "events"}
    if selected:
        context.update(_detail_context(request, selected))
    return render(request, "portal_events.html", context)


def _detail_context(request, event):
    user = request.user
    reg = Registration.objects.filter(event=event, user=user).first()
    friends = Connection.connected_ids(user)
    friend_regs = (Registration.objects.filter(event=event, user_id__in=friends).exclude(payment_status="failed")
                   .select_related("user__profile")[:3]) if friends else []
    friend_count = Registration.objects.filter(event=event, user_id__in=friends).exclude(payment_status="failed").count() if friends else 0
    now = timezone.now()
    closed = ""
    if event.status != "published":
        closed = {"pending": "Not open yet. We will let you know when it opens for registration.", "rejected": "This event needs a change. Edit it and save again.", "cancelled": "This event is cancelled."}.get(event.status, "")
    elif (event.ends_at or event.starts_at) < now:
        closed = "This event has ended."
    elif not event.registration_open:
        closed = "Registration is closed."
    elif event.places_left == 0 and not reg:
        closed = "All places are taken."
    elif event.payment_mode == "azampay" and not (azampay.payments_available() or selcom.available()):
        closed = "Payments for this event are not open yet."
    going = event.taken
    open_payment = reg.payments.filter(status="pending").order_by("-created_at").first() if reg and event.payment_mode == "azampay" else None
    if reg and open_payment is not None:
        state = "paying"
    elif reg and event.payment_mode == "azampay" and reg.payment_status == "failed":
        state = "retry"
    elif reg and reg.payment_status != "failed":
        state = "going"
    else:
        state = "closed" if closed else "open"
    last_payment = open_payment if state == "paying" else None
    site = SiteSettings.load()
    return {"reg": reg, "state": state, "last_payment": last_payment,
            "hero_default": site.hero_image.url if site.hero_image else f"{settings.STATIC_URL}img/hero.webp", "friend_regs": friend_regs, "friend_count": friend_count, "closed": closed, "going_count": going,
            "providers": MNO_PROVIDERS, "is_owner": event.created_by_id == user.pk, "people_range": range(1, 6),
            "mobile_on": azampay.payments_available(), "selcom_on": selcom.available(),
            "pay_later": bool(reg and event.payment_mode == "azampay" and event.pay_when != "before" and reg.payment_status == "pending" and state == "going")}


# ─────────────────────────────────────────────────────────────
# REGISTRATION
# ─────────────────────────────────────────────────────────────
def register_member(user, event, data):
    """
    Registers a member, or starts the AzamPay payment again after a failed one.
    Returns (registration, payment, error). Used by the portal and the apps.
    """
    from types import SimpleNamespace

    detail = _detail_context(SimpleNamespace(user=user), event)
    existing = detail["reg"]
    retry = detail["state"] == "retry"
    if detail["state"] == "paying":
        return existing, detail["last_payment"], None
    if detail["closed"] and not retry:
        return None, None, detail["closed"]
    if existing and not retry:
        return existing, None, None
    if over_limit(f"register:{user.pk}", 20, 3600):
        return None, None, "Too many attempts. Please wait a little and try again."
    try:
        people = min(max(int(data.get("people", 1)), 1), 5)
    except (TypeError, ValueError):
        people = 1
    pay_now = event.payment_mode == "azampay" and event.pay_when == "before"
    if pay_now:
        error = _payment_details_error(user, data)
        if error:
            return None, None, error
    phone = azampay.normalise_phone(str(data.get("phone", "") or "")) or user.phone
    with transaction.atomic():
        event = Event.objects.select_for_update().get(pk=event.pk)
        if retry:
            reg = existing
            reg.payment_status = "pending"
            reg.save(update_fields=["payment_status", "updated_at"])
        else:
            if event.places_left is not None and people > event.places_left:
                return None, None, f"Only {event.places_left} place{'s' if event.places_left != 1 else ''} left."
            reg = Registration.objects.create(
                event=event, user=user, name=user.get_full_name(), phone=phone or "", email=user.email,
                member_id=user.profile.member_id or "", people=people, amount=event.fee * people,
                payment_status="none" if not event.is_paid else "pending",
            )
    if pay_now:
        payment, error = _start_payment(reg, user, data)
        return (reg, None, error) if error else (reg, payment, None)
    if event.payment_mode == "azampay":
        when = "at the event" if event.pay_when == "during" else "after the event"
        text = f"You are registered for {event.title}. Pay {reg.amount:,} TSh through Alumni Connect {when}."
    elif event.is_paid:
        text = f"You are registered for {event.title}. Pay {reg.amount:,} TSh to the organiser{' before the event' if event.pay_when == 'before' else ' at or after the event'}."
    else:
        text = f"You are registered for {event.title}. Your ticket is ready."
    notify(user, "event", text, reverse("portal:ticket", args=[event.slug]), email_subject=f"You are registered for {event.title}",
           button="See your ticket", email_lines=[text, f"Your ticket code is {reg.ticket_code}."])
    registration_received(event, user, reg)
    tastes.learn(user, tastes.topics_of(f"{event.title} {getattr(event, 'description', '')}"), "register")
    return reg, None, None


def _payment_details_error(user, data):
    if data.get("pay_by") == "selcom" and selcom.available():
        return ""
    if not azampay.payments_available():
        return "Mobile money prompts are not open right now. Choose card or mobile money on Selcom."
    if not (azampay.normalise_phone(str(data.get("phone", "") or "")) or user.phone):
        return "Enter the mobile money number that will pay."
    if str(data.get("provider", "") or "") not in dict(MNO_PROVIDERS):
        return "Choose your mobile money network."
    return ""


def _start_payment(reg, user, data):
    """Starts paying for a registration: on Selcom's page or with a prompt on the phone. Returns (payment, error)."""
    phone = azampay.normalise_phone(str(data.get("phone", "") or "")) or azampay.normalise_phone(user.phone or "") or ""
    if data.get("pay_by") == "selcom" and selcom.available():
        payment = Payment.objects.create(purpose="event", registration=reg, amount=reg.amount, phone=phone, gateway="selcom")
        try:
            start_selcom(payment, user.get_full_name(), user.email, phone, reg.event.title)
        except selcom.SelcomError as exc:
            settle_payment(payment.pk, False, message=str(exc))
            return None, str(exc)
        return payment, None
    payment = Payment.objects.create(purpose="event", registration=reg, amount=reg.amount, phone=phone, provider=str(data.get("provider", "")))
    if not azampay.test_mode():
        try:
            payment.provider_reference = azampay.mno_checkout(payment)
            payment.save(update_fields=["provider_reference"])
        except azampay.AzamPayError as exc:
            settle_payment(payment.pk, False, message=str(exc))
            return None, str(exc)
    return payment, None


def pay_registration(user, event, data):
    """Pays an entry fee due at or after the event. Returns (payment, error)."""
    reg = Registration.objects.filter(event=event, user=user).first()
    if reg is None or event.payment_mode != "azampay" or reg.payment_status not in ("pending", "failed"):
        return None, "There is nothing to pay for this event."
    if reg.payments.filter(status="pending").exists():
        return reg.payments.filter(status="pending").order_by("-created_at").first(), None
    if not event.pay_open:
        return None, "You can pay from the day of the event."
    if over_limit(f"pay:{user.pk}", 20, 3600):
        return None, "Too many attempts. Please wait a little and try again."
    error = _payment_details_error(user, data)
    if error:
        return None, error
    return _start_payment(reg, user, data)


@require_POST
def register(request, slug):
    event = get_object_or_404(Event, slug=slug, status="published")
    back = reverse("portal:event", args=[slug])
    had = Registration.objects.filter(event=event, user=request.user).exclude(payment_status="failed").exists()
    reg, payment, error = register_member(request.user, event, request.POST)
    if error:
        messages.error(request, error)
        return redirect(back)
    if payment is not None:
        if payment.gateway == "selcom" and payment.checkout_url:
            return redirect(payment.checkout_url)
        return redirect("portal:pay", pk=payment.pk)
    messages.success(request, "You are already registered." if had else "You are registered.")
    return redirect(back)


@require_POST
def event_pay(request, slug):
    event = get_object_or_404(Event, slug=slug, status="published")
    payment, error = pay_registration(request.user, event, request.POST)
    if error:
        messages.error(request, error)
        return redirect("portal:event", slug=slug)
    if payment.gateway == "selcom" and payment.checkout_url and payment.status == "pending":
        return redirect(payment.checkout_url)
    return redirect("portal:pay", pk=payment.pk)


def cancel_registration(reg):
    open_payment = reg.event.payment_mode == "azampay" and reg.payment_status == "pending"
    if reg.payment_status == "paid" or open_payment or (reg.payment_status == "pending" and reg.payment_reference):
        return False, "This place is paid for or a payment is in progress. Please speak to the organiser."
    reg.delete()
    return True, "Your registration is cancelled."


def add_reference(reg, ref, user):
    ref = (ref or "").strip()[:60]
    if not ref:
        return False, "Enter the reference from your payment message."
    if reg.payment_status != "paid":
        reg.payment_reference = ref
        reg.save(update_fields=["payment_reference", "updated_at"])
        organiser = reg.event.created_by
        if organiser:
            notify(organiser, "event", f"{user} paid for {reg.event.title}. Reference {ref}.", reverse("portal:event_people", args=[reg.event.slug]), actor=user)
    return True, "Thank you. The organiser will confirm your payment."


@require_POST
def cancel(request, slug):
    reg = get_object_or_404(Registration.objects.select_related("event"), event__slug=slug, user=request.user)
    done, message = cancel_registration(reg)
    (messages.success if done else messages.error)(request, message)
    return redirect("portal:event", slug=slug)


@require_POST
def reference(request, slug):
    """For events paid to the organiser: the member adds the mobile money reference so the organiser can match it."""
    reg = get_object_or_404(Registration.objects.select_related("event__created_by"), event__slug=slug, user=request.user, event__payment_mode="organiser")
    done, message = add_reference(reg, request.POST.get("reference"), request.user)
    (messages.success if done else messages.error)(request, message)
    return redirect("portal:event", slug=slug)


def ticket(request, slug):
    reg = get_object_or_404(Registration.objects.select_related("event__event_type"), event__slug=slug, user=request.user)
    return render(request, "portal_ticket.html", {"reg": reg, "event": reg.event, "nav_key": "events"})


@require_GET
def ticket_qr(request, slug):
    reg = get_object_or_404(Registration, event__slug=slug, user=request.user)
    image = qrcode.make(ticket_url(reg.ticket_code), box_size=10, border=2)
    out = io.BytesIO()
    image.save(out, "PNG")
    response = HttpResponse(out.getvalue(), content_type="image/png")
    response["Cache-Control"] = "private, max-age=3600"
    response.private_cache = True
    return response


@require_GET
def calendar_file(request, slug):
    event = _visible(request.user, slug)
    stamp = lambda d: timezone.localtime(d, dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")  # noqa: E731
    ends = event.ends_at or (event.starts_at + timedelta(hours=2))
    clean = lambda t: t.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")  # noqa: E731
    body = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Alumni Connect//Events//EN", "BEGIN:VEVENT",
        f"UID:{event.pk}@alumniconnect", f"DTSTAMP:{stamp(timezone.now())}", f"DTSTART:{stamp(event.starts_at)}", f"DTEND:{stamp(ends)}",
        f"SUMMARY:{clean(event.title)}", f"LOCATION:{clean(event.place)}",
        f"URL:{settings.SITE_URL}{reverse('portal:event', args=[event.slug])}", "END:VEVENT", "END:VCALENDAR", "",
    ])
    response = HttpResponse(body, content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{event.slug}.ics"'
    return response


# ─────────────────────────────────────────────────────────────
# PAYMENT STATUS
# ─────────────────────────────────────────────────────────────
def _own_payment(request, pk):
    return get_object_or_404(Payment.objects.select_related("registration__event"), pk=pk, registration__user=request.user)


def pay(request, pk):
    payment = _own_payment(request, pk)
    return render(request, "portal_pay.html", {"payment": payment, "event": payment.registration.event, "test_mode": azampay.test_mode(), "nav_key": "events"})


@require_GET
def pay_status(request, pk):
    return JsonResponse({"status": _own_payment(request, pk).status})


@require_POST
def pay_test(request, pk):
    if not azampay.test_mode():
        raise Http404()
    payment = _own_payment(request, pk)
    success = request.POST.get("result") == "paid"
    settle_payment(payment.pk, success, provider_reference="TEST" + payment.external_id[-8:], message="Test checkout", amount=payment.amount if success else None)
    return redirect("portal:pay", pk=payment.pk)


# ─────────────────────────────────────────────────────────────
# MEMBER EVENTS
# Free events and events paid at or after the day go live at once.
# Events that collect money before the day wait for staff approval.
# ─────────────────────────────────────────────────────────────
class MemberEventForm(EventForm):
    """A member's event. Fees are paid into the Alumni Connect account and sent to the organiser afterwards."""

    has_fee = forms.ChoiceField(choices=[("no", "No"), ("yes", "Yes")], initial="no", widget=forms.RadioSelect, required=False,
                                label="Does the event need an entry fee?")

    class Meta(EventForm.Meta):
        fields = ["title", "event_type", "starts_at", "ends_at", "place", "capacity", "fee", "pay_when",
                  "organiser_name", "organiser_network", "organiser_number", "remind_reps", "description", "cover"]
        labels = {"title": "Event name", "event_type": "Type", "starts_at": "Date and time", "ends_at": "Ends", "capacity": "Places available",
                  "fee": "Entry fee in TSh", "pay_when": "When do people pay?", "organiser_name": "Name on the account we send the money to",
                  "organiser_network": "Network or bank", "organiser_number": "Phone or account number",
                  "description": "About the event", "cover": "Cover photo or poster"}
        help_texts = {"organiser_number": "We send the fees collected here after they are paid.",
                      "remind_reps": "For events like the Eid al-Adha meat distribution. Every class representative gets an email with the event and its link."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.fee:
            self.initial["has_fee"] = "yes"
        self.fields["pay_when"].choices = PAY_WHEN
        self.fields["event_type"].queryset = EventType.objects.all()
        self.fields["place"].widget.attrs["placeholder"] = "Venue, or online"
        self.fields["capacity"].widget.attrs["placeholder"] = "No limit"
        self.fields["fee"].widget.attrs["placeholder"] = "0 for no charge"
        self.fields["fee"].required = False
        self.fields["description"].required = True

    def clean_fee(self):
        return self.cleaned_data.get("fee") or 0

    def clean(self):
        data = forms.ModelForm.clean(self)
        starts, ends = data.get("starts_at"), data.get("ends_at")
        if starts and ends and ends <= starts:
            self.add_error("ends_at", "The end must be after the start.")
        if starts and starts < timezone.now() and not self.instance.pk:
            self.add_error("starts_at", "Choose a date in the future.")
        if not data.get("has_fee"):
            # The apps send only the fee; a fee above zero means yes.
            data["has_fee"] = "yes" if data.get("fee") else "no"
        if data.get("has_fee") == "yes":
            if not data.get("fee"):
                self.add_error("fee", "Enter the entry fee.")
            if not data.get("pay_when"):
                self.add_error("pay_when", "Choose when people pay.")
            for name in ("organiser_name", "organiser_network", "organiser_number"):
                if not data.get(name):
                    self.add_error(name, "Needed so we can send you the money collected.")
            data["payment_mode"] = "azampay"
        else:
            data["fee"], data["payment_mode"], data["pay_when"] = 0, "free", "before"
        return data

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.fee, obj.payment_mode, obj.pay_when = self.cleaned_data["fee"], self.cleaned_data["payment_mode"], self.cleaned_data["pay_when"]
        if commit:
            obj.save()
        return obj


def save_member_event(user, form, event):
    """Saves a member's event with the review rule. Returns (event, message) or (None, error)."""
    before = {f: getattr(event, f) for f in PAYMENT_FIELDS} if event else {}
    was = event.status if event else ""
    if not event and over_limit(f"event:{user.pk}", 10, 86400):
        return None, "You have created many events today. Please try again tomorrow."
    obj = form.save(commit=False)
    new = obj._state.adding
    if new:
        obj.created_by = user
        obj.status = "pending"
        obj.apply_review_rule(by_staff=False)
    elif obj.status == "rejected":
        obj.status = "pending" if obj.needs_review else "published"
    elif obj.needs_review and any(before[f] != getattr(obj, f) for f in PAYMENT_FIELDS):
        obj.status = "pending"
    obj.save()
    if new or (obj.status == "pending" and was != "pending"):
        event_created(obj)
    if obj.status == "published":
        share_event(obj)
        remind_reps(obj)
        return obj, "Your event is live." if new else "Your event is saved."
    return obj, ("Your event is saved. Payments before the event must be approved by the alumni admins first. "
                 "Please contact them to get this approved so it can be listed.")


def event_form(request, slug=None):
    user = request.user
    event = get_object_or_404(Event, slug=slug, created_by=user) if slug else None
    if event and event.status == "cancelled":
        raise Http404()
    form = MemberEventForm(request.POST or None, request.FILES or None, instance=event)
    if request.method == "POST" and form.is_valid():
        obj, message = save_member_event(user, form, event)
        if obj is None:
            messages.error(request, message)
            return redirect("portal:events")
        messages.success(request, message)
        return redirect("portal:event", slug=obj.slug)
    return render(request, "portal_event_form.html", {"form": form, "event": event, "nav_key": "events"})


def cancel_member_event(event, by):
    if event.status != "cancelled":
        event.status = "cancelled"
        event.save(update_fields=["status", "updated_at"])
        for reg in event.registrations.select_related("user").exclude(user=None):
            notify(reg.user, "event", f"{event.title} is cancelled by the organiser.", reverse("portal:events"), actor=by,
                   email_subject=f"{event.title} is cancelled", email_lines=[f"{event.title} on {timezone.localtime(event.starts_at):%d %B %Y} is cancelled by the organiser."])


def update_person(event, reg, status, paid, by):
    """The organiser sets a person's status and, for events paid to them, confirms the payment."""
    if status not in event.event_type.status_list:
        return False, "Choose a status."
    reg.status = status
    fields = ["status", "updated_at"]
    if event.payment_mode == "organiser" and paid and reg.payment_status != "paid":
        reg.payment_status = "paid"
        fields.append("payment_status")
        if reg.user:
            notify(reg.user, "event", f"The organiser confirmed your payment for {event.title}.", reverse("portal:ticket", args=[event.slug]), actor=by)
    reg.save(update_fields=fields)
    thank(reg)
    return True, f"{reg.name} updated."


@require_POST
def event_cancel(request, slug):
    event = get_object_or_404(Event, slug=slug, created_by=request.user)
    if event.status != "cancelled":
        cancel_member_event(event, request.user)
        messages.success(request, "The event is cancelled and everyone registered is told.")
    return redirect(f"{reverse('portal:events')}?tab=mine")


@require_POST
def event_delete(request, slug):
    """An organiser deletes an event nobody has registered for. Events with registrations are cancelled instead."""
    event = get_object_or_404(Event, slug=slug, created_by=request.user)
    if event.registrations.exists():
        messages.error(request, "People have registered, so cancel the event instead. They will be told.")
        return redirect("portal:event", slug=slug)
    title = event.title
    event.delete()
    messages.success(request, f"{title} deleted.")
    return redirect(f"{reverse('portal:events')}?tab=mine")


class PersonForm(forms.Form):
    status = forms.CharField(max_length=40)
    paid = forms.BooleanField(required=False)


def event_people(request, slug):
    """The organiser's list of who registered, with their status and payment."""
    event = get_object_or_404(Event.objects.select_related("event_type"), slug=slug, created_by=request.user)
    statuses = event.event_type.status_list
    if request.method == "POST":
        reg = get_object_or_404(Registration, pk=request.POST.get("reg"), event=event)
        form = PersonForm(request.POST)
        if form.is_valid():
            done, message = update_person(event, reg, form.cleaned_data["status"], form.cleaned_data["paid"], request.user)
            (messages.success if done else messages.error)(request, message)
        return redirect("portal:event_people", slug=slug)
    rows = event.registrations.select_related("user").order_by("name")
    totals = {"people": sum(r.people for r in rows if r.payment_status != "failed"), "paid": sum(r.amount for r in rows if r.payment_status == "paid")}
    return render(request, "portal_event_people.html", {"event": event, "rows": rows, "statuses": statuses, "totals": totals, "nav_key": "events"})
