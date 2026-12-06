from datetime import datetime

from django import forms
from django.utils import timezone

from .models import Session

MAX_SLOTS = 30


class SessionForm(forms.ModelForm):
    class Meta:
        model = Session
        fields = ["title", "mode", "meeting_link", "venue", "map_url", "notes"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 3}), "mode": forms.RadioSelect}

    def __init__(self, *args, kinds=None, **kwargs):
        super().__init__(*args, **kwargs)
        if kinds:
            self.fields["kind"] = forms.ChoiceField(choices=kinds, label="Type")
            self.order_fields(["kind", "title", "mode"])
            if self.instance.pk:
                self.fields["kind"].initial = self.instance.kind

    def clean_meeting_link(self):
        return _https(self.cleaned_data.get("meeting_link"))

    def clean_map_url(self):
        return _https(self.cleaned_data.get("map_url"))

    def clean(self):
        data = super().clean()
        if data.get("mode") == "online" and not data.get("meeting_link"):
            self.add_error("meeting_link", "Add the meeting link for an online session.")
        if data.get("mode") == "physical" and not data.get("venue"):
            self.add_error("venue", "Add the place for an in person session.")
        return data


def _https(value):
    if value and not value.lower().startswith("https://"):
        raise forms.ValidationError("Use a full link starting with https://")
    return value


def read_slots(post):
    """Reads the time slot rows. Returns (slots, error) where slots are (starts, ends, capacity)."""
    days, starts, ends, caps = (post.getlist(k) for k in ("slot_day", "slot_start", "slot_end", "slot_cap"))
    slots = []
    for day, start, end, cap in zip(days, starts, ends, caps):
        if not (day or start or end):
            continue
        try:
            d = datetime.strptime(day, "%Y-%m-%d").date()
            s = datetime.strptime(start, "%H:%M").time()
            e = datetime.strptime(end, "%H:%M").time()
            c = int(cap or 1)
        except ValueError:
            return [], "Check the dates and times of each slot."
        begins = timezone.make_aware(datetime.combine(d, s))
        finishes = timezone.make_aware(datetime.combine(d, e))
        if finishes <= begins:
            return [], "Each slot must end after it starts."
        if not 1 <= c <= 500:
            return [], "Places in a slot must be between 1 and 500."
        slots.append((begins, finishes, c))
    if not slots:
        return [], "Add at least one date and time."
    if len(slots) > MAX_SLOTS:
        return [], f"Add up to {MAX_SLOTS} slots."
    return sorted(slots), ""
