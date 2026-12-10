from django import forms
from django.contrib.auth import password_validation
from django.core.validators import FileExtensionValidator
from django.utils import timezone

from accounts.models import ACTIONS, AREAS, StaffGroup, User
from alumniconnect.validators import max_5mb
from content.models import BlogPost, FeaturedProfile, Partner, Question, Story, Testimonial, Topic
from events.models import Event, EventType, Registration
from giving.models import DONATION_METHODS, Campaign, Donation
from jobs.models import Job
from mentoring.models import MentorOffer
from profiles.models import Profile, School
from siteconfig.models import AppControl, BankAccount, PaymentKeys, SecuritySettings, SiteSettings

FIRST_YEAR = 1990


def year_choices():
    return [("", "N/A")] + [(str(y), str(y)) for y in range(timezone.now().year, FIRST_YEAR - 1, -1)]


class DateTimeInput(forms.DateTimeInput):
    input_type = "datetime-local"

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m-%dT%H:%M", **kwargs)


# ─────────────────────────────────────────────────────────────
# SIGN IN
# ─────────────────────────────────────────────────────────────
class LoginForm(forms.Form):
    email = forms.EmailField(widget=forms.EmailInput(attrs={"autocomplete": "username", "autofocus": True}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))


class CodeForm(forms.Form):
    code = forms.RegexField(regex=r"^\d{6}$", error_messages={"invalid": "Enter the 6 digit code."},
                            widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code", "maxlength": 6, "autofocus": True, "class": "code-in"}))


class SetPasswordForm(forms.Form):
    password1 = forms.CharField(label="New password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label="Repeat the password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        p1, p2 = data.get("password1"), data.get("password2")
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError("The two passwords do not match.")
        if p1:
            password_validation.validate_password(p1, self.user)
        return data


# ─────────────────────────────────────────────────────────────
# MEMBERS AND SCHOOLS
# ─────────────────────────────────────────────────────────────
class MemberForm(forms.Form):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    phone = forms.CharField(max_length=20, required=False)
    olevel_school = forms.ModelChoiceField(School.objects.none(), required=False, label="Form 4 / Year 10 school", empty_label="N/A")
    olevel_year = forms.ChoiceField(choices=(), required=False, label="Form 4 / Year 10, year finished")
    alevel_school = forms.ModelChoiceField(School.objects.none(), required=False, label="A-level / Year 12-13 school", empty_label="N/A")
    alevel_year = forms.ChoiceField(choices=(), required=False, label="A-level / Year 12-13, year finished")
    headline = forms.CharField(max_length=120, required=False, label="Work")
    workplace = forms.CharField(max_length=120, required=False)
    city = forms.CharField(max_length=80, required=False)
    country = forms.CharField(max_length=80, required=False)
    posts_jobs = forms.BooleanField(required=False, label="Can post jobs")
    mentors = forms.BooleanField(required=False, label="Offers mentoring")

    # Only a super admin sees these, on an existing member.
    FULL_FIELDS = ("photo", "remove_photo", "field", "bio", "member_id",
                   "show_email", "show_phone", "show_workplace", "show_in_search", "email_notes", "rep_olevel", "rep_alevel")

    def __init__(self, *args, member=None, full=False, **kwargs):
        self.member = member
        self.full = full and member is not None
        super().__init__(*args, **kwargs)
        schools = School.objects.filter(is_active=True) if member is None else School.objects.all()
        for name in ("olevel_school", "alevel_school"):
            self.fields[name].queryset = schools
        for name in ("olevel_year", "alevel_year"):
            self.fields[name].choices = year_choices()
        if self.full:
            self.fields["photo"] = forms.ImageField(required=False, label="Profile photo", help_text="JPG, PNG or WEBP, up to 5 MB",
                                                    validators=[max_5mb, FileExtensionValidator(["jpg", "jpeg", "png", "webp"])])
            self.fields["remove_photo"] = forms.BooleanField(required=False, label="Remove the photo")
            self.fields["field"] = forms.ModelChoiceField(Topic.objects.filter(kind="field"), required=False, label="Field of work", empty_label="None")
            self.fields["bio"] = forms.CharField(max_length=600, required=False, label="About", widget=forms.Textarea(attrs={"rows": 4}))
            self.fields["member_id"] = forms.CharField(max_length=20, required=False, label="Member ID",
                                                       help_text="A new ID is given by itself when the school or year it comes from changes. Type one here only to correct a mistake.")
            for name, label in (("show_email", "Members see the email"), ("show_phone", "Members see the phone"),
                                ("show_workplace", "Members see the workplace"), ("show_in_search", "Shown in the member directory"),
                                ("email_notes", "Gets email alerts"),
                                ("rep_olevel", "Class representative of their Form 4 / Year 10 batch"),
                                ("rep_alevel", "Class representative of their A-level / Year 12-13 batch")):
                self.fields[name] = forms.BooleanField(required=False, label=label)
            return
        if member is not None:
            # The member ID is fixed once given, so the school and year behind it stay as they are.
            locked = ("olevel_school", "olevel_year") if member.olevel_year else ("alevel_school", "alevel_year")
            for name in locked:
                self.fields[name].disabled = True
                self.fields[name].help_text = "Fixed by the member ID"

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        taken = User.objects.filter(email__iexact=email)
        if self.member is not None:
            taken = taken.exclude(pk=self.member.user_id)
        if taken.exists():
            raise forms.ValidationError("Another account already uses this email.")
        return email

    def clean_member_id(self):
        value = (self.cleaned_data.get("member_id") or "").strip().upper()
        if value and Profile.objects.filter(member_id=value).exclude(pk=self.member.pk).exists():
            raise forms.ValidationError("Another member already has this ID.")
        return value or None

    def clean(self):
        data = super().clean()
        for level, label in (("olevel", "Form 4 / Year 10"), ("alevel", "A-level / Year 12-13")):
            school, year = data.get(f"{level}_school"), data.get(f"{level}_year")
            if bool(school) != bool(year):
                self.add_error(f"{level}_year", f"Choose both the {label} school and year, or N/A for both.")
            data[f"{level}_year"] = int(year) if year else None
        if not data.get("olevel_year") and not data.get("alevel_year") and not self.errors:
            raise forms.ValidationError("Add a Form 4 / Year 10 or an A-level / Year 12-13 school and year.")
        for level, label in (("olevel", "Form 4 / Year 10"), ("alevel", "A-level / Year 12-13")):
            if data.get(f"rep_{level}") and not data.get(f"{level}_year"):
                self.add_error(f"rep_{level}", f"Add their {label} school and year first.")
        return data


class SchoolForm(forms.ModelForm):
    class Meta:
        model = School
        fields = ["name", "code", "logo", "order", "is_active"]
        labels = {"is_active": "Shown at sign up"}

    def clean_code(self):
        code = self.cleaned_data["code"].upper()
        if self.instance.pk and self.instance.code != code and Profile.objects.filter(member_id__regex=rf"^[0-9]{{4}}{self.instance.code}-").exists():
            raise forms.ValidationError("Members already have IDs with this code, so it cannot change.")
        return code


class InviteForm(forms.Form):
    emails = forms.CharField(widget=forms.Textarea(attrs={"rows": 5}), help_text="One email address per line, up to 50.")

    def clean_emails(self):
        items = [line.strip().lower() for line in self.cleaned_data["emails"].replace(",", "\n").splitlines() if line.strip()]
        if len(items) > 50:
            raise forms.ValidationError("Send at most 50 invitations at a time.")
        field = forms.EmailField()
        bad = []
        for item in items:
            try:
                field.clean(item)
            except forms.ValidationError:
                bad.append(item)
        if bad:
            raise forms.ValidationError(f"Check these addresses: {', '.join(bad[:5])}")
        return sorted(set(items))


class MemberEmailForm(forms.Form):
    subject = forms.CharField(max_length=120)
    body = forms.CharField(widget=forms.Textarea(attrs={"rows": 8}), max_length=5000, label="Message")


# ─────────────────────────────────────────────────────────────
# EVENTS
# ─────────────────────────────────────────────────────────────
class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ["title", "event_type", "starts_at", "ends_at", "place", "online_link", "capacity", "registration_open", "remind_reps", "fee",
                  "payment_mode", "pay_when", "organiser_name", "organiser_network", "organiser_number", "description", "cover"]
        widgets = {"starts_at": DateTimeInput(), "ends_at": DateTimeInput(), "description": forms.Textarea(attrs={"rows": 6})}
        labels = {"event_type": "Kind", "fee": "Fee in TSh", "payment_mode": "How people pay"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["pay_when"].required = False

    def clean(self):
        data = super().clean()
        data["pay_when"] = data.get("pay_when") or "before"
        starts, ends = data.get("starts_at"), data.get("ends_at")
        if starts and ends and ends <= starts:
            self.add_error("ends_at", "The end must be after the start.")
        fee, mode = data.get("fee") or 0, data.get("payment_mode")
        if fee > 0 and mode == "free":
            self.add_error("payment_mode", "Choose how people pay the fee.")
        if fee > 0 and mode == "organiser":
            for name in ("organiser_name", "organiser_network", "organiser_number"):
                if not data.get(name):
                    self.add_error(name, "Needed when people pay the organiser directly.")
        return data


class EventTypeForm(forms.ModelForm):
    class Meta:
        model = EventType
        fields = ["name", "statuses", "colour", "order"]


class RegistrationForm(forms.ModelForm):
    class Meta:
        model = Registration
        fields = ["name", "phone", "email", "member_id", "people", "status", "payment_status", "amount", "payment_reference", "note"]
        labels = {"member_id": "Member ID", "people": "Number of people", "amount": "Amount paid in TSh"}

    def __init__(self, *args, event=None, **kwargs):
        super().__init__(*args, **kwargs)
        statuses = event.event_type.status_list if event else []
        self.fields["status"] = forms.ChoiceField(choices=[(s, s) for s in statuses])
        if event and not event.is_paid:
            for name in ("payment_status", "amount", "payment_reference"):
                del self.fields[name]


class BulkStatusForm(forms.Form):
    ids = forms.CharField()
    status = forms.CharField(max_length=40)


# ─────────────────────────────────────────────────────────────
# CONTENT
# ─────────────────────────────────────────────────────────────
class BlogPostForm(forms.ModelForm):
    class Meta:
        model = BlogPost
        fields = ["title", "topic", "published_at", "is_published", "excerpt", "cover", "body"]
        widgets = {"published_at": DateTimeInput(), "body": forms.Textarea(attrs={"rows": 12}), "excerpt": forms.Textarea(attrs={"rows": 3})}
        labels = {"is_published": "Published", "published_at": "Publish on"}


class StoryForm(forms.ModelForm):
    class Meta:
        model = Story
        fields = ["name", "subtitle", "topic", "quote", "photo", "order", "is_published"]
        labels = {"is_published": "Published"}


class TestimonialForm(forms.ModelForm):
    class Meta:
        model = Testimonial
        fields = ["name", "class_year", "quote", "photo", "order", "is_published"]
        widgets = {"quote": forms.Textarea(attrs={"rows": 3})}
        labels = {"is_published": "Published"}


class FeaturedProfileForm(forms.ModelForm):
    class Meta:
        model = FeaturedProfile
        fields = ["name", "class_label", "role", "tag", "note", "photo", "order", "is_published"]
        labels = {"is_published": "Published"}


class PartnerForm(forms.ModelForm):
    class Meta:
        model = Partner
        fields = ["name", "website", "logo", "order", "is_published"]
        labels = {"is_published": "Published"}


class QuestionForm(forms.ModelForm):
    class Meta:
        model = Question
        fields = ["question", "answer", "order", "is_published"]
        widgets = {"answer": forms.Textarea(attrs={"rows": 4})}
        labels = {"is_published": "Published"}


class TopicForm(forms.ModelForm):
    class Meta:
        model = Topic
        fields = ["kind", "name", "colour", "order"]
        labels = {"kind": "Used for"}


class JobForm(forms.ModelForm):
    class Meta:
        model = Job
        fields = ["title", "workplace", "location", "kind", "work_mode", "closes_on", "apply_link", "status", "show_on_website", "logo", "description"]
        widgets = {"closes_on": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"), "description": forms.Textarea(attrs={"rows": 6})}
        labels = {"show_on_website": "Show on the home page", "apply_link": "How to apply"}


class MentorOfferForm(forms.ModelForm):
    class Meta:
        model = MentorOffer
        fields = ["mentor", "topics", "mode", "available", "places", "is_open", "show_on_website", "about"]
        widgets = {"about": forms.Textarea(attrs={"rows": 4})}
        labels = {"show_on_website": "Show on the home page"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["mentor"].queryset = User.objects.filter(profile__isnull=False, is_active=True).order_by("first_name")
        self.fields["mentor"].label_from_instance = lambda u: f"{u} ({u.profile.member_id})"

    def after_save(self, offer):
        Profile.objects.filter(user=offer.mentor).update(mentors=True)


# ─────────────────────────────────────────────────────────────
# GIVING
# ─────────────────────────────────────────────────────────────
class CampaignForm(forms.ModelForm):
    class Meta:
        model = Campaign
        fields = ["title", "summary", "goal", "pledge_deadline", "impact_label", "impact_value", "cover", "order", "is_active", "description"]
        widgets = {"summary": forms.Textarea(attrs={"rows": 3}), "description": forms.Textarea(attrs={"rows": 6}), "pledge_deadline": forms.DateInput(attrs={"type": "date"})}
        labels = {"goal": "Goal in TSh", "is_active": "Open for giving"}


class PledgeReceiveForm(forms.Form):
    method = forms.ChoiceField(choices=[c for c in DONATION_METHODS if c[0] != "azampay"], label="How it was paid")
    amount = forms.IntegerField(min_value=500, label="Amount received in TSh")
    note = forms.CharField(max_length=240, required=False, label="Note", help_text="For example the bank slip or transaction number")


class DonationRecordForm(forms.ModelForm):
    class Meta:
        model = Donation
        fields = ["campaign", "name", "email", "phone", "amount", "method", "anonymous", "note"]
        labels = {"amount": "Amount in TSh", "anonymous": "Hide the name on the website"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["method"].choices = [c for c in self.fields["method"].choices if c[0] != "azampay"]


# ─────────────────────────────────────────────────────────────
# PLATFORM
# ─────────────────────────────────────────────────────────────
SITE_SECTIONS = [
    ("Organisation", ["site_name", "organisation_name", "founded_year", "short_description"]),
    ("Contact", ["email", "phone", "whatsapp", "office_hours", "address", "map_link"]),
    ("Social links", ["facebook", "instagram", "linkedin", "x", "youtube", "tiktok"]),
    ("Apps", ["play_link", "appstore_link", "appgallery_link", "apk_link", "show_app_section", "show_footer_badges"]),
    ("Search and sharing", ["google_verification", "bing_verification", "share_text", "share_card", "logo", "site_icon", "hero_image"]),
    ("Emails and site status", ["sender_name", "reply_to", "email_footer", "site_open", "joining_open"]),
    ("Mobile money for pledges", ["mobile_money"]),
    ("Policy pages", ["privacy_text", "terms_text", "community_text", "child_safety_text", "deletion_text"]),
]


POLICY_HELP = ("Start a line with ## for a heading and leave a blank line between paragraphs. {site_name}, {organisation}, {email}, {phone}, "
               "{address} and {site_url} are filled in from these settings. Empty the box to go back to the standard wording.")


class SiteSettingsForm(forms.ModelForm):
    class Meta:
        model = SiteSettings
        fields = [name for _, names in SITE_SECTIONS for name in names]
        widgets = {**{f: forms.Textarea(attrs={"rows": 14}) for f in ("privacy_text", "terms_text", "community_text", "child_safety_text", "deletion_text")},
                   "mobile_money": forms.Textarea(attrs={"rows": 3})}
        help_texts = {f: POLICY_HELP for f in ("privacy_text", "terms_text", "community_text", "child_safety_text", "deletion_text")}
        labels = {"privacy_text": "Privacy policy", "terms_text": "Terms of use", "community_text": "Community rules", "child_safety_text": "Child safety standards",
                  "deletion_text": "Delete your account page", "hero_image": "Home page photo", "linkedin": "LinkedIn", "youtube": "YouTube", "tiktok": "TikTok", "whatsapp": "WhatsApp"}

    def sections(self):
        return [(title, [self[name] for name in names]) for title, names in SITE_SECTIONS]


class BankAccountForm(forms.ModelForm):
    class Meta:
        model = BankAccount
        fields = ["bank_name", "account_name", "account_number", "branch", "swift", "currency", "order", "shown"]

    def clean_account_number(self):
        return " ".join(self.cleaned_data["account_number"].split())

    def clean_swift(self):
        value = self.cleaned_data["swift"].replace(" ", "").upper()
        if value and not (value.isalnum() and len(value) in (8, 11)):
            raise forms.ValidationError("A SWIFT code has 8 or 11 letters and numbers.")
        return value


class AppControlForm(forms.ModelForm):
    class Meta:
        model = AppControl
        fields = ["min_android", "min_ios", "unread_email_minutes", "background_check_minutes", "digest_time", "support_whatsapp", "banner", "news_title", "news_steps"]
        widgets = {"digest_time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"), "news_steps": forms.Textarea(attrs={"rows": 5})}

    def clean_news_steps(self):
        lines = [line.strip() for line in self.cleaned_data.get("news_steps", "").splitlines() if line.strip()]
        if len(lines) > 5:
            raise forms.ValidationError("Keep the update tour to 5 lines or fewer.")
        if any(len(line) > 220 for line in lines):
            raise forms.ValidationError("Keep each line under 220 characters.")
        return "\n".join(lines)


class SecuritySettingsForm(forms.ModelForm):
    class Meta:
        model = SecuritySettings
        fields = ["lock_after", "lock_minutes", "idle_minutes", "staff_code", "new_device_alert", "auto_block"]


class StaffUserForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "phone", "staff_group", "is_superuser"]
        labels = {"staff_group": "Group", "is_superuser": "Super admin"}

    def __init__(self, *args, can_make_super=False, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("first_name", "last_name"):
            self.fields[name].required = True
        if not can_make_super:
            del self.fields["is_superuser"]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another account already uses this email.")
        return email

    def clean(self):
        data = super().clean()
        if not data.get("staff_group") and not data.get("is_superuser", self.instance.is_superuser):
            self.add_error("staff_group", "Choose a group.")
        return data


class StaffGroupForm(forms.ModelForm):
    class Meta:
        model = StaffGroup
        fields = ["name", "about"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        perms = self.instance.perms if self.instance.pk else {}
        for area, _ in AREAS:
            for action in ACTIONS:
                self.fields[f"p_{area}_{action}"] = forms.BooleanField(required=False, initial=action in perms.get(area, []))

    def matrix(self):
        return [(label, [self[f"p_{area}_{action}"] for action in ACTIONS]) for area, label in AREAS]

    def save(self, commit=True):
        group = super().save(commit=False)
        group.perms = {area: [a for a in ACTIONS if self.cleaned_data.get(f"p_{area}_{a}")] for area, _ in AREAS}
        group.perms = {k: v for k, v in group.perms.items() if v}
        if commit:
            group.save()
        return group


class BlockAddressForm(forms.Form):
    ip = forms.GenericIPAddressField(label="Address")
    reason = forms.CharField(max_length=200)


class PaymentKeysForm(forms.ModelForm):
    """Secret boxes start empty. Leaving one blank keeps what is saved."""

    azampay_client_secret = forms.CharField(required=False, label="AzamPay client secret", widget=forms.PasswordInput(render_value=False))
    azampay_api_key = forms.CharField(required=False, label="AzamPay API key", widget=forms.PasswordInput(render_value=False))
    azampay_callback_token = forms.CharField(required=False, label="AzamPay callback token", widget=forms.PasswordInput(render_value=False),
                                             help_text="A long random word. It is part of the callback address you give AzamPay.")
    selcom_api_key = forms.CharField(required=False, label="Selcom API key", widget=forms.PasswordInput(render_value=False))
    selcom_api_secret = forms.CharField(required=False, label="Selcom API secret", widget=forms.PasswordInput(render_value=False))
    selcom_webhook_token = forms.CharField(required=False, label="Selcom webhook token", widget=forms.PasswordInput(render_value=False),
                                           help_text="A long random word. It is part of the webhook address Selcom calls.")
    clear = forms.MultipleChoiceField(required=False, choices=[(f, f) for f in PaymentKeys.SECRETS], widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = PaymentKeys
        fields = ["azampay_mode", "azampay_app_name", "azampay_client_id", "selcom_mode", "selcom_vendor"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in PaymentKeys.SECRETS:
            self.fields[name].help_text = (self.fields[name].help_text + " " if self.fields[name].help_text else "") + self.instance.hint(name) + "."
            self.fields[name].widget.attrs.update({"autocomplete": "new-password", "maxlength": "300"})

    def clean(self):
        data = super().clean()
        def has(name):
            return bool((data.get(name) or "").strip() or (self.instance.reveal(name) and name not in (data.get("clear") or [])))
        if data.get("azampay_mode") in ("sandbox", "live"):
            missing = [label for name, label in (("azampay_app_name", "app name"), ("azampay_client_id", "client ID")) if not data.get(name)]
            missing += [label for name, label in (("azampay_client_secret", "client secret"), ("azampay_api_key", "API key"), ("azampay_callback_token", "callback token")) if not has(name)]
            if missing:
                raise forms.ValidationError(f"AzamPay needs its {', '.join(missing)} before it can be switched on.")
        if data.get("selcom_mode") == "live":
            missing = ([] if data.get("selcom_vendor") else ["vendor number"]) + [label for name, label in (("selcom_api_key", "API key"), ("selcom_api_secret", "API secret"), ("selcom_webhook_token", "webhook token")) if not has(name)]
            if missing:
                raise forms.ValidationError(f"Selcom needs its {', '.join(missing)} before it can be switched on.")
        return data

    def save(self, commit=True):
        obj = super().save(commit=False)
        for name in PaymentKeys.SECRETS:
            value = (self.cleaned_data.get(name) or "").strip()
            if value:
                obj.keep(name, value)
            elif name in (self.cleaned_data.get("clear") or []):
                obj.keep(name, "")
        if commit:
            obj.save()
        return obj
