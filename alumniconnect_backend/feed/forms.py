from django import forms

from .models import AUDIENCES, REPORT_REASONS


class PostForm(forms.Form):
    body = forms.CharField(max_length=3600, required=False, widget=forms.Textarea)
    kind = forms.ChoiceField(choices=[("post", "Post"), ("question", "Question")], initial="post")
    audience = forms.ChoiceField(choices=AUDIENCES, initial="all")
    action = forms.ChoiceField(choices=[("publish", "Post"), ("draft", "Save draft")], initial="publish")


class EditForm(forms.Form):
    body = forms.CharField(max_length=3600, required=False)


class CommentForm(forms.Form):
    body = forms.CharField(max_length=1600, error_messages={"required": "Write a comment first."})

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError("Write a comment first.")
        return body


class ReportForm(forms.Form):
    reason = forms.ChoiceField(choices=REPORT_REASONS)
    note = forms.CharField(max_length=300, required=False)
