from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view

from alumniconnect.queries import match_list, match_words
from giving import azampay, selcom
from giving.azampay import normalise_phone
from giving.forms import PledgeForm
from giving.models import MNO_PROVIDERS, Campaign, Donation, Payment, Pledge
from giving.services import create_pledge, settle_payment, start_selcom
from siteconfig.models import SiteSettings

from . import serial
from .base import fail, form_fail, limited, ok, page_of


def _details():
    site = SiteSettings.load()
    return {
        "office": {"address": site.address, "hours": site.office_hours, "phone": site.phone, "map_link": site.map_link},
        "banks": [{"name": b.bank_name, "account_name": b.account_name, "account_number": b.account_number, "branch": b.branch,
                   "swift": b.swift, "currency": b.currency} for b in site.bank_accounts],
        "mobile_money": [line.strip() for line in site.mobile_money.splitlines() if line.strip()],
    }


# ─────────────────────────────────────────────────────────────
# GIVING
# Campaigns are created by the super admin in management only.
# Members give now by mobile money, or pledge now and pay later.
# ─────────────────────────────────────────────────────────────
@api_view(["GET"])
def campaigns(request):
    items = match_list([c for c in Campaign.objects.filter(is_active=True) if not c.is_complete], request.query_params.get("q", ""), lambda c: f"{c.title} {c.summary}")
    return ok({"campaigns": [serial.campaign(request, c) for c in items], "online": azampay.payments_available() or selcom.available(),
               "providers": [{"key": k, "label": label} for k, label in MNO_PROVIDERS]})


@api_view(["GET"])
def campaign(request, slug):
    c = get_object_or_404(Campaign, slug=slug, is_active=True)
    return ok({"campaign": serial.campaign(request, c), "online": (azampay.payments_available() or selcom.available()) and not c.is_complete,
               "mobile_on": azampay.payments_available(), "selcom_on": selcom.available(),
               "providers": [{"key": k, "label": label} for k, label in MNO_PROVIDERS]})


@api_view(["POST"])
def give(request, slug):
    """Gives now by mobile money. The member approves the prompt on their phone and the app checks the payment."""
    c = get_object_or_404(Campaign, slug=slug, is_active=True)
    by_selcom = request.data.get("pay_by") == "selcom" and selcom.available()
    if not (by_selcom or azampay.payments_available()) or c.is_complete:
        return fail("Online giving is not open. You can pledge now and pay later.")
    if limited(request, "give", 10, 3600):
        return fail("Too many attempts. Please wait a little and try again.", 429)
    try:
        amount = int(request.data.get("amount", 0))
    except (TypeError, ValueError):
        amount = 0
    if not 1000 <= amount <= 50_000_000:
        return fail("The smallest gift is TSh 1,000.", fields={"amount": ["The smallest gift is TSh 1,000."]})
    phone = normalise_phone(str(request.data.get("phone", "") or "")) or normalise_phone(request.user.phone or "")
    provider = str(request.data.get("provider", ""))
    if not phone and not by_selcom:
        return fail("Enter a Tanzanian mobile number, for example 0712 345 678.", fields={"phone": ["Enter a Tanzanian mobile number."]})
    if provider not in dict(MNO_PROVIDERS) and not by_selcom:
        return fail("Choose your mobile money network.", fields={"provider": ["Choose your network."]})
    user = request.user
    donation = Donation.objects.create(campaign=c, user=user, name=user.get_full_name(), email=user.email, phone=phone, amount=amount,
                                       anonymous=request.data.get("anonymous") in (True, "true", "1", 1), method="selcom" if by_selcom else "azampay")
    if by_selcom:
        payment = Payment.objects.create(purpose="donation", donation=donation, amount=amount, phone=phone or "", gateway="selcom")
        try:
            start_selcom(payment, user.get_full_name(), user.email, phone or "", f"Gift to {c.title}")
        except selcom.SelcomError as exc:
            settle_payment(payment.pk, False, message=str(exc))
            return fail(str(exc))
        return ok({"payment": {"id": str(payment.pk), "status": payment.status, "amount": amount, "gateway": "selcom",
                               "checkout_url": payment.checkout_url, "test_mode": selcom.test_mode()}}, "Finish paying on Selcom's page.", 201)
    payment = Payment.objects.create(purpose="donation", donation=donation, amount=amount, phone=phone, provider=provider)
    if not azampay.test_mode():
        try:
            payment.provider_reference = azampay.mno_checkout(payment)
            payment.save(update_fields=["provider_reference"])
        except azampay.AzamPayError as exc:
            settle_payment(payment.pk, False, message=str(exc))
            return fail(str(exc))
    return ok({"payment": {"id": str(payment.pk), "status": payment.status, "amount": amount, "test_mode": azampay.test_mode()}},
              "Approve the payment prompt on your phone.", 201)


@api_view(["POST"])
def pledge(request, slug):
    """Pledge now, pay later: in person at the office, or by bank or mobile money. Both send a branded email and a notification."""
    c = get_object_or_404(Campaign, slug=slug, is_active=True)
    if c.is_complete:
        return fail("This campaign has reached its goal. Thank you.")
    if limited(request, "pledge", 10, 3600):
        return fail("Too many attempts. Please wait a little and try again.", 429)
    user = request.user
    data = {"amount": request.data.get("amount"), "name": user.get_full_name(), "email": user.email, "phone": request.data.get("phone", "") or user.phone,
            "channel": request.data.get("channel"), "anonymous": request.data.get("anonymous") in (True, "true", "1", 1)}
    form = PledgeForm(data, stamped=False)
    if not form.is_valid():
        return form_fail(form)
    p = create_pledge(c, user, form.cleaned_data)
    return ok({"pledge": serial.pledge(p), **_details()}, f"Your pledge {p.reference} is recorded. We sent the details to your email.", 201)


@api_view(["GET"])
def my_giving(request):
    """Your pledges, or with ?kind=gifts what you gave online. Twenty a page, with the ways to pay."""
    if request.query_params.get("kind") == "gifts":
        page, meta = page_of(request, match_words(Donation.objects.filter(user=request.user, status="paid"), request.query_params.get("q", ""), "reference", "campaign__title").select_related("campaign").order_by("-paid_at", "-pk"))
        return ok({"gifts": [{"reference": d.reference, "campaign": d.campaign.title, "amount": d.amount, "paid_at": serial.stamp(d.paid_at)}
                             for d in page.object_list], **meta, **_details()})
    page, meta = page_of(request, match_words(Pledge.objects.filter(user=request.user), request.query_params.get("q", ""), "reference", "campaign__title").select_related("campaign").order_by("-created_at", "-pk"))
    return ok({"pledges": [serial.pledge(p) for p in page.object_list], **meta, **_details()})
