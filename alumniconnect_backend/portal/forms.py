from django import forms
from django.contrib.auth import password_validation
from django.core.validators import FileExtensionValidator

from accounts.models import User
from content.models import Topic
from alumniconnect.validators import max_5mb
from dashboard.forms import SetPasswordForm, year_choices
from giving.azampay import normalise_phone
from profiles.models import Profile, School

PHOTO = [max_5mb, FileExtensionValidator(["jpg", "jpeg", "png", "webp"])]


def find_member(identifier):
    """Finds an account by email or by phone number in any common format."""
    value = (identifier or "").strip()
    if "@" in value:
        return User.objects.filter(email__iexact=value).first()
    phone = normalise_phone(value)
    return User.objects.filter(phone=phone).first() if phone else None


class SignInForm(forms.Form):
    identifier = forms.CharField(max_length=254, label="Email or phone")
    password = forms.CharField(required=False, widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))
    method = forms.ChoiceField(choices=[("password", "Password"), ("code", "One time code")], initial="password")
    remember = forms.BooleanField(required=False)

    def clean(self):
        data = super().clean()
        if data.get("method") == "password" and not data.get("password"):
            self.add_error("password", "Enter your password.")
        return data


class CodeForm(forms.Form):
    code = forms.RegexField(regex=r"^\d{6}$", error_messages={"invalid": "Enter the 6 digit code."})


class JoinForm(forms.Form):
    """All three join steps travel in one form; the page shows them one at a time."""

    photo = forms.ImageField(required=False, validators=PHOTO)
    first_name = forms.CharField(max_length=60)
    last_name = forms.CharField(max_length=60)
    email = forms.EmailField()
    phone = forms.CharField(max_length=20, required=False)
    password = forms.CharField(widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    olevel_school = forms.ModelChoiceField(School.objects.none(), required=False, empty_label="N/A", label="Form 4 / Year 10 school")
    olevel_year = forms.ChoiceField(choices=(), required=False, label="Form 4 / Year 10, year finished")
    alevel_school = forms.ModelChoiceField(School.objects.none(), required=False, empty_label="N/A", label="A-level / Year 12-13 school")
    alevel_year = forms.ChoiceField(choices=(), required=False, label="A-level / Year 12-13, year finished")
    headline = forms.CharField(max_length=120, required=False, label="Job title")
    field = forms.ModelChoiceField(Topic.objects.none(), required=False, empty_label="Choose one", label="Field of work")
    workplace = forms.CharField(max_length=120, required=False)
    country = forms.CharField(max_length=80, initial="Tanzania")
    city = forms.CharField(max_length=80, required=False)
    posts_jobs = forms.BooleanField(required=False, label="I will post jobs")
    mentors = forms.BooleanField(required=False, label="I will mentor")
    terms = forms.BooleanField(error_messages={"required": "Please agree to the terms and privacy policy."})
    nickname = forms.CharField(required=False)

    STEP_FIELDS = {
        1: ["photo", "first_name", "last_name", "email", "phone", "password"],
        2: ["olevel_school", "olevel_year", "alevel_school", "alevel_year"],
        3: ["headline", "workplace", "field", "country", "city", "posts_jobs", "mentors", "terms"],
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        schools = School.objects.filter(is_active=True)
        self.fields["olevel_school"].queryset = schools
        self.fields["alevel_school"].queryset = schools
        self.fields["olevel_year"].choices = year_choices()
        self.fields["field"].queryset = Topic.objects.filter(kind="field")
        self.fields["alevel_year"].choices = year_choices()

    def first_step_with_errors(self):
        for step, names in self.STEP_FIELDS.items():
            if any(name in self.errors for name in names):
                return step
        return 1 if self.non_field_errors() else 3

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists. Sign in instead.")
        return email

    def clean_phone(self):
        raw = self.cleaned_data.get("phone", "").strip()
        if not raw:
            return ""
        phone = normalise_phone(raw)
        if not phone:
            raise forms.ValidationError("Enter a Tanzanian mobile number, for example 0712 345 678.")
        if User.objects.filter(phone=phone).exists():
            raise forms.ValidationError("An account with this phone number already exists.")
        return phone

    def clean(self):
        data = super().clean()
        if data.get("nickname"):
            raise forms.ValidationError("Please try that again.")
        for level, label in (("olevel", "Form 4 / Year 10"), ("alevel", "A-level / Year 12-13")):
            school, year = data.get(f"{level}_school"), data.get(f"{level}_year")
            if bool(school) != bool(year):
                self.add_error(f"{level}_year", f"Choose both the {label} school and year, or N/A for both.")
            data[f"{level}_year"] = int(year) if year else None
        if not data.get("olevel_year") and not data.get("alevel_year") and "olevel_year" not in self.errors:
            self.add_error("olevel_school", "Add the school where you finished Form 4 / Year 10 or A-level / Year 12-13.")
        if data.get("password"):
            probe = User(email=data.get("email", ""), first_name=data.get("first_name", ""), last_name=data.get("last_name", ""))
            try:
                password_validation.validate_password(data["password"], probe)
            except forms.ValidationError as exc:
                self.add_error("password", exc)
        return data


class ProfileForm(forms.ModelForm):
    first_name = forms.CharField(max_length=60)
    last_name = forms.CharField(max_length=60)
    phone = forms.CharField(max_length=20, required=False)

    class Meta:
        model = Profile
        fields = ["photo", "cover", "headline", "workplace", "field", "city", "country", "bio"]
        widgets = {"bio": forms.Textarea(attrs={"rows": 4})}
        labels = {"headline": "Job title"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = self.instance.user
        self.fields["first_name"].initial = user.first_name
        self.fields["last_name"].initial = user.last_name
        self.fields["phone"].initial = user.phone
        self.fields["field"].queryset = Topic.objects.filter(kind="field")
        self.fields["field"].empty_label = "Choose one"
        self.order_fields(["photo", "cover", "first_name", "last_name", "phone", "headline", "workplace", "field", "city", "country", "bio"])

    def clean_phone(self):
        raw = self.cleaned_data.get("phone", "").strip()
        if not raw:
            return ""
        phone = normalise_phone(raw)
        if not phone:
            raise forms.ValidationError("Enter a Tanzanian mobile number, for example 0712 345 678.")
        if User.objects.filter(phone=phone).exclude(pk=self.instance.user_id).exists():
            raise forms.ValidationError("Another account uses this phone number.")
        return phone

    def save(self, commit=True):
        profile = super().save(commit=False)
        user = profile.user
        user.first_name = self.cleaned_data["first_name"].strip()
        user.last_name = self.cleaned_data["last_name"].strip()
        user.phone = self.cleaned_data["phone"]
        if commit:
            user.save(update_fields=["first_name", "last_name", "phone"])
            profile.save()
        return profile


class PrivacyForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["private_profile", "show_email", "show_phone", "show_workplace", "show_in_search", "show_last_seen", "posts_jobs", "mentors"]
        labels = {"posts_jobs": "I post jobs", "mentors": "I offer mentoring"}


class ChangePasswordForm(SetPasswordForm):
    current = forms.CharField(label="Current password", widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))
    field_order = ["current", "password1", "password2"]

    def clean_current(self):
        if not self.user.check_password(self.cleaned_data["current"]):
            raise forms.ValidationError("Your current password is not right.")
        return self.cleaned_data["current"]


class CloseAccountForm(forms.Form):
    password = forms.CharField(widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        if not self.user.check_password(self.cleaned_data["password"]):
            raise forms.ValidationError("The password is not right.")
        return self.cleaned_data["password"]


class ForgotForm(forms.Form):
    identifier = forms.CharField(max_length=254, label="Email or phone")

