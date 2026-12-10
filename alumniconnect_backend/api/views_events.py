import io

import qrcode
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from events.checkin import ticket_url
from events.models import Event, EventType, Registration
from giving import azampay, selcom
from giving.models import MNO_PROVIDERS, Payment
from giving.services import settle_payment
from portal.views_events import (MemberEventForm, TABS, _detail_context, _listing, _visible, add_reference, cancel_member_event, pay_registration,
                                 cancel_registration, register_member, save_member_event, search_events, update_person)

from . import serial
from .base import fail, form_fail, ok, page_of


def _state(request, e):
    detail = _detail_context(request._request, e)
    reg = detail["reg"]
    return {
        "state": detail["state"], "closed": detail["closed"], "mine": e.created_by_id == request.user.pk,
        "registration": serial.registration(reg) if reg else None,
        "payment": {"id": str(detail["last_payment"].pk), "status": detail["last_payment"].status} if detail["last_payment"] else None,
        "friends": [serial.person(request, r.user) for r in detail["friend_regs"]], "friend_count": detail["friend_count"],
        "providers": [{"key": k, "label": label} for k, label in MNO_PROVIDERS],
        "calendar": f"/portal/events/{e.slug}/calendar.ics",
        "mobile_on": detail["mobile_on"], "selcom_on": detail["selcom_on"], "pay_later": detail["pay_later"], "pay_open": e.pay_open,
        "payout": {"name": e.organiser_name, "network_key": e.organiser_network, "number": e.organiser_number, "remind_reps": e.remind_reps,
                   "collected": e.collected, "paid_out": e.paid_out}
        if e.created_by_id == request.user.pk else None,
    }


def _payment_reply(payment):
    return {"id": str(payment.pk), "status": payment.status, "amount": payment.amount, "gateway": payment.gateway,
            "checkout_url": payment.checkout_url if payment.gateway == "selcom" else "",
            "test_mode": selcom.test_mode() if payment.gateway == "selcom" else azampay.test_mode()}


# ─────────────────────────────────────────────────────────────
# EVENTS
# ─────────────────────────────────────────────────────────────
@api_view(["GET"])
def events(request):
    tab = request.query_params.get("tab", "upcoming")
    tab = tab if tab in dict(TABS) else "upcoming"
    page, meta = page_of(request, search_events(_listing(request.user, tab), request.query_params.get("q", "")))
    return ok({"events": [serial.event(request, e) for e in page.object_list], "tab": tab,
               "tabs": [{"key": k, "label": label} for k, label in TABS], **meta})


@api_view(["GET"])
def event_detail(request, slug):
    e = _visible(request.user, slug)
    going = Registration.objects.filter(event=e).exclude(payment_status="failed").aggregate(n=Sum("people"))["n"] or 0
    return ok({"event": serial.event(request, e, going), **_state(request, e)})


@api_view(["POST"])
def register(request, slug):
    """Registers, or starts the mobile money prompt for paid events. The app then checks the payment until it settles."""
    e = get_object_or_404(Event, slug=slug, status="published")
    reg, payment, error = register_member(request.user, e, request.data)
    if error:
        return fail(error)
    data = {"registration": serial.registration(reg)}
    if payment is not None:
        data["payment"] = _payment_reply(payment)
        return ok(data, "Finish paying on Selcom's page." if payment.gateway == "selcom" else "Approve the payment prompt on your phone.")
    return ok(data, "You are registered.")


@api_view(["POST"])
def unregister(request, slug):
    reg = get_object_or_404(Registration.objects.select_related("event"), event__slug=slug, user=request.user)
    done, message = cancel_registration(reg)
    return ok(message=message) if done else fail(message)


@api_view(["POST"])
def payment_reference(request, slug):
    reg = get_object_or_404(Registration.objects.select_related("event__created_by"), event__slug=slug, user=request.user, event__payment_mode="organiser")
    done, message = add_reference(reg, str(request.data.get("reference", "")), request.user)
    return ok(message=message) if done else fail(message)


@api_view(["POST"])
def event_pay(request, slug):
    """Pays an entry fee due at or after the event."""
    e = get_object_or_404(Event, slug=slug, status="published")
    payment, error = pay_registration(request.user, e, request.data)
    if error:
        return fail(error)
    return ok({"payment": _payment_reply(payment)}, "Finish paying on Selcom's page." if payment.gateway == "selcom" else "Approve the payment prompt on your phone.")


@api_view(["GET"])
def payment_status(request, pk):
    payment = Payment.objects.filter(pk=pk).filter(Q(registration__user=request.user) | Q(donation__user=request.user)).first()
    if payment is None:
        return fail("Not found.", 404)
    payment = selcom.check(payment)
    return ok({"status": payment.status, "message": payment.message if payment.status == "failed" else ""})


@api_view(["POST"])
def payment_test(request, pk):
    """Only in test mode: finishes a payment the way the payment service would."""
    payment = Payment.objects.filter(pk=pk).filter(Q(registration__user=request.user) | Q(donation__user=request.user)).first()
    if payment is None or not (selcom.test_mode() if payment.gateway == "selcom" else azampay.test_mode()):
        return fail("Not found.", 404)
    success = request.data.get("result") == "paid"
    settle_payment(payment.pk, success, provider_reference="TEST" + payment.external_id[-8:], message="Test checkout", amount=payment.amount if success else None)
    payment.refresh_from_db()
    return ok({"status": payment.status})


@api_view(["GET"])
def ticket(request, slug):
    reg = get_object_or_404(Registration.objects.select_related("event__event_type"), event__slug=slug, user=request.user)
    return ok({"registration": serial.registration(reg), "event": serial.event(request, reg.event)})


@api_view(["GET"])
def ticket_qr(request, slug):
    reg = get_object_or_404(Registration, event__slug=slug, user=request.user)
    image = qrcode.make(ticket_url(reg.ticket_code), box_size=10, border=2)
    out = io.BytesIO()
    image.save(out, "PNG")
    response = HttpResponse(out.getvalue(), content_type="image/png")
    response["Cache-Control"] = "private, max-age=3600"
    return response


# ─────────────────────────────────────────────────────────────
# MEMBER EVENTS
# Free events and events paid on or after the day go live at once;
# events that take money before the day wait for the team.
# ─────────────────────────────────────────────────────────────
@api_view(["GET"])
def event_types(request):
    return ok({"types": [{"id": t.pk, "name": t.name, "colour": t.colour, "statuses": t.status_list} for t in EventType.objects.all()]})


@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def event_save(request, slug=None):
    e = get_object_or_404(Event, slug=slug, created_by=request.user) if slug else None
    if e and e.status == "cancelled":
        return fail("This event is cancelled.", 404)
    form = MemberEventForm(request.data, request.FILES, instance=e)
    if not form.is_valid():
        return form_fail(form)
    obj, message = save_member_event(request.user, form, e)
    if obj is None:
        return fail(message, 429)
    return ok({"event": serial.event(request, obj)}, message, 200 if e else 201)


@api_view(["POST"])
def event_cancel(request, slug):
    e = get_object_or_404(Event, slug=slug, created_by=request.user)
    cancel_member_event(e, request.user)
    return ok(message="The event is cancelled and everyone registered is told.")


@api_view(["DELETE"])
def event_delete(request, slug):
    e = get_object_or_404(Event, slug=slug, created_by=request.user)
    if e.registrations.exists():
        return fail("People have registered, so cancel the event instead. They will be told.")
    e.delete()
    return ok(message="Event deleted.")


@api_view(["GET", "POST"])
def event_people(request, slug):
    e = get_object_or_404(Event.objects.select_related("event_type"), slug=slug, created_by=request.user)
    if request.method == "POST":
        reg = get_object_or_404(Registration, pk=request.data.get("registration"), event=e)
        paid = request.data.get("paid") in (True, "true", "1", 1)
        done, message = update_person(e, reg, str(request.data.get("status", ""))[:40], paid, request.user)
        if not done:
            return fail(message)
        reg.refresh_from_db()
        return ok({"registration": serial.registration(reg)}, message)
    regs = e.registrations.all()
    q = (request.query_params.get("q") or "").strip()[:80]
    rows = regs.filter(Q(name__icontains=q) | Q(member_id__icontains=q) | Q(phone__icontains=q) | Q(ticket_code__iexact=q)) if q else regs
    page, meta = page_of(request, rows.order_by("name", "pk"), 30)
    totals = regs.exclude(payment_status="failed").aggregate(people=Sum("people"))
    paid = regs.filter(payment_status="paid").aggregate(amount=Sum("amount"))
    return ok({"event": serial.event(request, e), "statuses": e.event_type.status_list,
               "registrations": [serial.registration(r) for r in page.object_list],
               "totals": {"people": totals["people"] or 0, "paid": paid["amount"] or 0},
               "updated_at": serial.stamp(timezone.now()), **meta})
