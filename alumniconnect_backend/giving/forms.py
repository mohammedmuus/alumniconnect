import time

from django import forms
from django.core import signing

from .azampay import normalise_phone
from .models import MNO_PROVIDERS, PLEDGE_CHANNELS

FORM_SALT = "giving.donate"
MIN_SECONDS = 3
MAX_SECONDS = 60 * 60 * 3


def form_stamp():
    return signing.dumps(int(time.time()), salt=FORM_SALT)


class DonateForm(forms.Form):
    amount = forms.IntegerField(min_value=1000, max_value=50_000_000, error_messages={"min_value": "The smallest gift is TSh 1,000."})
    name = forms.CharField(max_length=120)
    email = forms.EmailField(required=False, help_text="For your receipt")
    pay_by = forms.ChoiceField(choices=[("mobile", "Mobile money prompt on my phone"), ("selcom", "Card or mobile money on Selcom")], initial="mobile",
                               required=False, label="How to pay")
    phone = forms.CharField(max_length=20, help_text="The number that will pay")
    provider = forms.ChoiceField(choices=[("", "Choose your network")] + MNO_PROVIDERS, label="Network", required=False)
    anonymous = forms.BooleanField(required=False, label="Do not show my name")
    nickname = forms.CharField(required=False, max_length=50, label="Leave this empty")
    stamp = forms.CharField(widget=forms.HiddenInput)

    def clean_phone(self):
        phone = normalise_phone(self.cleaned_data["phone"])
        if not phone:
            raise forms.ValidationError("Enter a Tanzanian mobile number, for example 0712 345 678.")
        return phone

    def clean_name(self):
        return " ".join(self.cleaned_data["name"].split())

    def clean(self):
        data = super().clean()
        trap = bool(data.get("nickname"))
        try:
            started = signing.loads(self.data.get("stamp", ""), salt=FORM_SALT)
            elapsed = time.time() - int(started)
            too_fast_or_old = elapsed < MIN_SECONDS or elapsed > MAX_SECONDS
        except (signing.BadSignature, TypeError, ValueError):
            too_fast_or_old = True
        if trap or too_fast_or_old:
            raise forms.ValidationError("Please try that again.")
        if data.get("pay_by") != "selcom" and not data.get("provider") and "provider" not in self.errors:
            self.add_error("provider", "Choose your mobile money network.")
        return data


class PledgeForm(forms.Form):
    """Pledge now, pay later. The website form carries the spam checks; the app form does not need them."""

    amount = forms.IntegerField(min_value=1000, max_value=500_000_000, error_messages={"min_value": "The smallest pledge is TSh 1,000."})
    name = forms.CharField(max_length=120)
    email = forms.EmailField(help_text="We send your pledge ID and how to pay here")
    phone = forms.CharField(max_length=20, required=False)
    channel = forms.ChoiceField(choices=PLEDGE_CHANNELS, widget=forms.RadioSelect, label="How you will pay",
                                error_messages={"required": "Choose how you will pay."})
    anonymous = forms.BooleanField(required=False, label="Do not show my name")
    nickname = forms.CharField(required=False, max_length=50, label="Leave this empty")
    stamp = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, stamped=True, **kwargs):
        self.stamped = stamped
        super().__init__(*args, **kwargs)

    def clean_name(self):
        return " ".join(self.cleaned_data["name"].split())

    def clean_phone(self):
        raw = self.cleaned_data.get("phone", "").strip()
        if not raw:
            return ""
        phone = normalise_phone(raw)
        if not phone:
            raise forms.ValidationError("Enter a Tanzanian mobile number, for example 0712 345 678.")
        return phone

    def clean(self):
        data = super().clean()
        if self.stamped:
            try:
                elapsed = time.time() - int(signing.loads(self.data.get("stamp", ""), salt=FORM_SALT))
                bad = elapsed < MIN_SECONDS or elapsed > MAX_SECONDS
            except (signing.BadSignature, TypeError, ValueError):
                bad = True
            if bad or data.get("nickname"):
                raise forms.ValidationError("Please try that again.")
        return data


class PledgeProofForm(forms.Form):
    proof = forms.FileField(label="Receipt or transaction message", help_text="A photo, screenshot or PDF, up to 5 MB.")
    note = forms.CharField(label="Note", max_length=240, required=False, help_text="For example the bank, date or transaction ID.")

    def clean_proof(self):
        f = self.cleaned_data["proof"]
        if f.size > 5 * 1024 * 1024:
            raise forms.ValidationError("The file is larger than 5 MB.")
        ext = f.name.rsplit(".", 1)[-1].lower() if "." in f.name else ""
        head = f.read(16)
        f.seek(0)
        if ext == "pdf":
            if not head.startswith(b"%PDF"):
                raise forms.ValidationError("This PDF could not be read.")
            return f
        if ext not in ("jpg", "jpeg", "png", "webp"):
            raise forms.ValidationError("Send a photo, screenshot or PDF.")
        from PIL import Image

        try:
            Image.open(f).verify()
        except Exception:
            raise forms.ValidationError("This picture could not be read.")
        f.seek(0)
        return f

    def clean_note(self):
        return " ".join(self.cleaned_data.get("note", "").split())
