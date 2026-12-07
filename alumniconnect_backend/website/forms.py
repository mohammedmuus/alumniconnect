import time

from django import forms
from django.core import signing

FORM_SALT = "website.contact"
MIN_SECONDS = 3
MAX_SECONDS = 60 * 60 * 3


def contact_stamp():
    return signing.dumps(int(time.time()), salt=FORM_SALT)


class ContactForm(forms.Form):
    name = forms.CharField(max_length=120)
    email = forms.EmailField(max_length=254)
    phone = forms.CharField(max_length=20, required=False)
    subject = forms.CharField(max_length=150, required=False)
    message = forms.CharField(max_length=3000, min_length=5)
    nickname = forms.CharField(required=False, max_length=50)
    stamp = forms.CharField(required=False)

    def clean_name(self):
        return " ".join(self.cleaned_data["name"].split())

    def clean_subject(self):
        return " ".join(self.cleaned_data.get("subject", "").split())

    def clean_phone(self):
        phone = self.cleaned_data.get("phone", "").strip()
        if phone and not all(c.isdigit() or c in " +-()" for c in phone):
            raise forms.ValidationError("Enter a phone number using digits only.")
        return phone

    def clean_message(self):
        return self.cleaned_data["message"].strip()

    def clean(self):
        data = super().clean()
        try:
            elapsed = time.time() - int(signing.loads(self.data.get("stamp", ""), salt=FORM_SALT))
            bad = elapsed < MIN_SECONDS or elapsed > MAX_SECONDS
        except (signing.BadSignature, TypeError, ValueError):
            bad = True
        if bad or data.get("nickname"):
            raise forms.ValidationError("Please try that again.")
        return data
