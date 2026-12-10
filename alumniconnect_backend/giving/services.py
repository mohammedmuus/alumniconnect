from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from audit.utils import log
from emails.utils import send_branded

from .models import Payment
from .receipts import event_receipt_pdf, receipt_pdf


def start_selcom(payment, name, email, phone, remarks):
    """Sends a payment to Selcom's secure page. In test mode the built in test checkout stands in. Returns the address to open."""
    from . import selcom

    if selcom.test_mode():
        url = settings.SITE_URL.rstrip("/") + reverse("website:selcom_return", args=[payment.pk])
    else:
        url = selcom.create_order(payment, name, email, phone, remarks)
    payment.checkout_url = url
    payment.save(update_fields=["checkout_url"])
    return url


def settle_payment(payment_id, success, provider_reference="", message="", raw=None, amount=None):
    """
    Marks one AzamPay payment as paid or failed, exactly once.
    A repeated callback for the same payment changes nothing.
    """
    with transaction.atomic():
        payment = Payment.objects.select_for_update().select_related("donation", "registration").get(pk=payment_id)
        if payment.status != "pending":
            return payment, False
        if success and amount is not None and int(amount) != payment.amount:
            success = False
            message = f"Amount mismatch: expected {payment.amount}, received {amount}"
        now = timezone.now()
        payment.status = "paid" if success else "failed"
        payment.provider_reference = (provider_reference or "")[:80]
        payment.message = (message or "")[:240]
        payment.callback = raw or {}
        payment.completed_at = now
        payment.save()

        donation = payment.donation
        if donation is not None and donation.status == "pending":
            donation.status = payment.status
            donation.paid_at = now if success else None
            donation.save(update_fields=["status", "paid_at"])
        registration = payment.registration
        if registration is not None:
            # A fee due at or after the event stays owed when one attempt fails; the place is kept.
            later = registration.event.pay_when != "before"
            registration.payment_status = "pending" if (not success and later) else payment.status
            if success:
                registration.payment_reference = payment.provider_reference or payment.external_id
            registration.save(update_fields=["payment_status", "payment_reference", "updated_at"])

    record = f"Payment {payment.external_id}"
    log(None, "payment", record, f"{payment.get_status_display()}, TSh {payment.amount:,}")
    if success and donation is not None and donation.email:
        pdf = receipt_pdf(donation)
        send_branded(
            donation.email, "Thank you for your gift", "donation_receipt", {"donation": donation},
            attachments=[(f"{donation.name} {donation.reference} receipt.pdf", pdf, "application/pdf")],
        )
    if donation is not None and donation.user_id:
        from notifications.models import notify
        if success:
            notify(donation.user, "giving", f"We received your gift of {donation.amount:,} TSh to {donation.campaign.title}. Your receipt is in your email.",
                   reverse("portal:giving"))
        else:
            notify(donation.user, "giving", f"Your gift to {donation.campaign.title} did not go through. No money was taken.", reverse("portal:giving"))
    if registration is not None and registration.user_id:
        from notifications.models import notify
        event = registration.event
        if success:
            from events.notify import registration_received
            registration_received(event, registration.user, registration)
            notify(registration.user, "event", f"Payment received. Your ticket for {event.title} is ready.", reverse("portal:ticket", args=[event.slug]))
            if registration.user.email:
                name = registration.user.get_full_name()
                send_branded(registration.user.email, f"Your receipt and ticket for {event.title}", "member_note", {
                    "name": registration.user.first_name, "button": "See your ticket",
                    "link": settings.SITE_URL.rstrip("/") + reverse("portal:ticket", args=[event.slug]),
                    "lines": [f"We received {payment.amount:,} TSh for {event.title}.", f"Your ticket code is {registration.ticket_code}. Show it at the entrance.",
                              "Your receipt is attached."],
                }, attachments=[(f"{name} {payment.provider_reference or payment.external_id} receipt.pdf", event_receipt_pdf(payment), "application/pdf")])
        else:
            notify(registration.user, "event", f"Your payment for {event.title} did not go through.", reverse("portal:event", args=[event.slug]))
    return payment, True


# ─────────────────────────────────────────────────────────────
# PLEDGES
# Pledge now, pay later: in person at the office, or by bank transfer
# or mobile money with the pledge ID as the reference.
# ─────────────────────────────────────────────────────────────
def create_pledge(campaign, user, data):
    from notifications.models import notify

    from .models import Pledge

    pledge = Pledge.objects.create(campaign=campaign, user=user if user and user.is_authenticated else None, name=data["name"], email=data["email"],
                                   phone=data.get("phone", ""), amount=data["amount"], anonymous=data.get("anonymous", False), channel=data["channel"])
    template = "pledge_office" if pledge.channel == "office" else "pledge_transfer"
    send_branded(pledge.email, f"Your pledge {pledge.reference}", template, {"pledge": pledge})
    if pledge.user_id:
        where = "Bring it to the alumni office" if pledge.channel == "office" else "Pay by bank or mobile money"
        notify(pledge.user, "giving", f"Your pledge {pledge.reference} of TSh {pledge.amount:,} to {campaign.title} is recorded. {where} with this ID.",
               reverse("portal:giving"))
    log(None, "created", f"Pledge {pledge.reference}", f"TSh {pledge.amount:,}, {pledge.get_channel_display()}", actor=pledge.user)
    return pledge


def receive_pledge(pledge, by, method, amount, note=""):
    """Turns a pledge into a paid gift, sends the receipt and tells the member."""
    from notifications.models import notify

    from .models import Donation, Pledge

    with transaction.atomic():
        pledge = Pledge.objects.select_for_update().get(pk=pledge.pk)
        if pledge.status != "open":
            return pledge, False
        now = timezone.now()
        donation = Donation.objects.create(campaign=pledge.campaign, user=pledge.user, name=pledge.name, email=pledge.email, phone=pledge.phone,
                                           amount=amount, anonymous=pledge.anonymous, method=method, status="paid", paid_at=now,
                                           note=(f"Pledge {pledge.reference}. {note}".strip())[:240], recorded_by=by)
        pledge.status, pledge.donation, pledge.closed_at, pledge.closed_by = "received", donation, now, by
        pledge.note = note[:240]
        pledge.save(update_fields=["status", "donation", "closed_at", "closed_by", "note"])
    pdf = receipt_pdf(donation)
    send_branded(donation.email, "Thank you for your gift", "donation_receipt", {"donation": donation},
                 attachments=[(f"{donation.name} {donation.reference} receipt.pdf", pdf, "application/pdf")])
    if pledge.user_id:
        notify(pledge.user, "giving", f"We received your pledge {pledge.reference}. Thank you for giving TSh {amount:,} to {pledge.campaign.title}.", reverse("portal:giving"))
    return pledge, True


def cancel_pledge(pledge, by):
    from .models import Pledge

    updated = Pledge.objects.filter(pk=pledge.pk, status="open").update(status="cancelled", closed_at=timezone.now(), closed_by=by)
    return bool(updated)


# ─────────────────────────────────────────────────────────────
# PLEDGE REMINDERS AND PROOF OF PAYMENT
# ─────────────────────────────────────────────────────────────
PAID_SALT = "giving.pledge.paid"
PAID_LINK_DAYS = 120


def pledge_paid_link(pledge):
    from django.core import signing

    token = signing.dumps(str(pledge.pk), salt=PAID_SALT, compress=True)
    return settings.SITE_URL + reverse("website:pledge_paid", args=[token])


def pledge_from_token(token):
    from django.core import signing

    from .models import Pledge

    try:
        pk = signing.loads(token, salt=PAID_SALT, max_age=PAID_LINK_DAYS * 86400)
    except signing.BadSignature:
        return None
    return Pledge.objects.select_related("campaign").filter(pk=pk).first()


def remind_pledge(pledge):
    from notifications.models import notify

    send_branded(pledge.email, f"Reminder: your pledge {pledge.reference}", "pledge_reminder", {"pledge": pledge, "paid_link": pledge_paid_link(pledge)})
    if pledge.user_id:
        due = pledge.campaign.pledge_deadline.strftime("%d %b %Y")
        notify(pledge.user, "giving", f"Your pledge {pledge.reference} of TSh {pledge.amount:,} is due by {due}.", reverse("portal:giving"))
    type(pledge).objects.filter(pk=pledge.pk).update(reminded_at=timezone.now(), reminders_sent=pledge.reminders_sent + 1)


def proof_received(pledge):
    """Tells every superadmin that a member sent proof of payment for a pledge."""
    from accounts.models import User

    link = settings.SITE_URL + reverse("dashboard:pledges") + f"?q={pledge.reference}"
    for email in User.objects.filter(is_superuser=True, is_active=True).exclude(email="").values_list("email", flat=True):
        send_branded(email, f"Pledge {pledge.reference} paid, please confirm", "pledge_proof_admin", {"pledge": pledge, "link": link})
