import json

from django import forms

from .models import Test

MAX_QUESTIONS = 60


class TestForm(forms.ModelForm):
    questions_json = forms.CharField(widget=forms.HiddenInput, required=False)

    class Meta:
        model = Test
        fields = ["title", "instructions", "minutes", "closes_at"]
        widgets = {"instructions": forms.Textarea(attrs={"rows": 3}), "closes_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")}
        labels = {"minutes": "Minutes allowed"}

    def clean_minutes(self):
        minutes = self.cleaned_data["minutes"]
        if not 5 <= minutes <= 240:
            raise forms.ValidationError("Allow between 5 and 240 minutes.")
        return minutes

    def clean_questions_json(self):
        try:
            items = json.loads(self.cleaned_data.get("questions_json") or "[]")
        except ValueError:
            raise forms.ValidationError("The questions could not be read. Please try again.")
        if not isinstance(items, list):
            raise forms.ValidationError("The questions could not be read. Please try again.")
        clean = []
        for item in items[:MAX_QUESTIONS]:
            if not isinstance(item, dict):
                continue
            text = str(item.get("text", "")).strip()[:1000]
            kind = "short" if item.get("kind") == "short" else "choice"
            try:
                points = max(1, min(20, int(item.get("points", 1))))
            except (TypeError, ValueError):
                points = 1
            if not text:
                continue
            q = {"text": text, "kind": kind, "points": points, "choices": [], "answer": None}
            if kind == "choice":
                raw = item.get("choices") if isinstance(item.get("choices"), list) else []
                try:
                    picked = int(item.get("answer"))
                except (TypeError, ValueError):
                    picked = -1
                choices, answer = [], -1
                for i, c in enumerate(raw):
                    c = str(c).strip()[:300]
                    if c and len(choices) < 8:
                        if i == picked:
                            answer = len(choices)
                        choices.append(c)
                if len(choices) < 2:
                    raise forms.ValidationError(f"Give at least two choices for: {text[:60]}")
                if answer < 0:
                    raise forms.ValidationError(f"Mark the right choice for: {text[:60]}")
                q.update(choices=choices, answer=answer)
            clean.append(q)
        if not clean:
            raise forms.ValidationError("Add at least one question.")
        return clean
