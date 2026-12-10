from django.contrib import messages
from django.db.models import Count, Q, Sum
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from alumniconnect.branding import build_pdf, build_workbook, pdf_table, pdf_title, styles
from audit.utils import log
from content.models import BlogPost, FeaturedProfile, Partner, Question, Story, Testimonial, Topic
from giving.models import DONATION_METHODS, DONATION_STATUS, PLEDGE_CHANNELS, PLEDGE_STATUS, Campaign, Donation, Pledge
from giving.services import cancel_pledge, receive_pledge

from .access import excel, paginate, pdf, staff_can, super_only
from jobs.models import Job
from mentoring.models import MentorOffer

from .forms import JobForm, MentorOfferForm, BlogPostForm, CampaignForm, DonationRecordForm, PledgeReceiveForm, FeaturedProfileForm, PartnerForm, QuestionForm, StoryForm, TestimonialForm, TopicForm

# ─────────────────────────────────────────────────────────────
# CONTENT TYPES SHOWN ON THE WEBSITE
# key: (label, model, form, search fields, image field, line under the title)
# ─────────────────────────────────────────────────────────────
KINDS = {
    "jobs": ("Jobs", Job, JobForm, ["title", "workplace", "location"], "logo", lambda o: f"{o.workplace}. {o.get_status_display()}{'. On the home page' if o.show_on_website else ''}"),
    "mentors": ("Mentors", MentorOffer, MentorOfferForm, ["mentor__first_name", "mentor__last_name", "topics"], None, lambda o: f"{o.topics}{'. On the home page' if o.show_on_website else ''}"),
    "blog": ("Blog", BlogPost, BlogPostForm, ["title", "excerpt"], "cover", lambda o: f"{o.topic or 'News'}. {timezone.localtime(o.published_at):%d %b %Y}"),
    "stories": ("Where they are now", Story, StoryForm, ["name", "subtitle", "quote"], "photo", lambda o: o.subtitle),
    "testimonials": ("Testimonials", Testimonial, TestimonialForm, ["name", "quote"], "photo", lambda o: f"Class of {o.class_year}"),
    "featured": ("Hero profiles", FeaturedProfile, FeaturedProfileForm, ["name", "role"], "photo", lambda o: f"{o.class_label}. {o.role}"),
    "partners": ("Partners", Partner, PartnerForm, ["name"], "logo", lambda o: o.website),
    "questions": ("Questions", Question, QuestionForm, ["question", "answer"], None, lambda o: o.answer[:90]),
    "topics": ("Filter topics", Topic, TopicForm, ["name"], None, lambda o: o.get_kind_display()),
}


def _kind(kind):
    if kind not in KINDS:
        raise Http404()
    return KINDS[kind]


@staff_can("content")
def content_list(request, kind="blog"):
    label, model, _, fields, image, line = _kind(kind)
    qs = model.objects.all()
    q = request.GET.get("q", "").strip()
    if q:
        cond = Q()
        for f in fields:
            cond |= Q(**{f"{f}__icontains": q})
        qs = qs.filter(cond)
    page = paginate(request, qs, 30)
    items = [{"obj": o, "title": str(o), "line": line(o), "img": getattr(o, image) if image else None, "published": getattr(o, "is_published", getattr(o, "status", "open") != "removed")} for o in page]
    tabs = [(k, v[0], v[1].objects.count()) for k, v in KINDS.items()]
    return render(request, "content.html", {"kind": kind, "label": label, "page": page, "items": items, "tabs": tabs, "has_image": bool(image)})


@staff_can("content", "change")
def content_edit(request, kind, pk=None):
    label, model, form_class, *_ = _kind(kind)
    obj = get_object_or_404(model, pk=pk) if pk else None
    if obj is None and not request.user.can("content", "add"):
        return render(request, "denied.html", status=403)
    form = form_class(request.POST or None, request.FILES or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        if obj.pk is None and hasattr(obj, "owner_id") and obj.owner_id is None:
            obj.owner = request.user
        obj.save()
        form.save_m2m()
        if hasattr(form, "after_save"):
            form.after_save(obj)
        log(request, "changed" if pk else "created", f"{label}: {obj}")
        messages.success(request, f"{obj} saved.")
        return redirect("dashboard:content", kind=kind)
    return render(request, "form_page.html", {"form": form, "title": f"Edit {obj}" if obj else f"New in {label}", "crumb": f"Content / {label}",
                                              "back_url": reverse("dashboard:content", args=[kind]),
                                              "delete_url": reverse("dashboard:content_delete", args=[kind, obj.pk]) if obj else ""})


@staff_can("content", "delete")
@require_POST
def content_delete(request, kind, pk):
    label, model, *_ = _kind(kind)
    obj = get_object_or_404(model, pk=pk)
    name = str(obj)
    obj.delete()
    log(request, "deleted", f"{label}: {name}")
    messages.success(request, f"{name} deleted.")
    return redirect("dashboard:content", kind=kind)


# ─────────────────────────────────────────────────────────────
# GIVING
# ─────────────────────────────────────────────────────────────
@staff_can("giving")
def giving(request):
    campaigns = Campaign.objects.annotate(
        raised_sum=Sum("donations__amount", filter=Q(donations__status="paid")),
        gifts=Count("donations", filter=Q(donations__status="paid")),
    )
    qs = Donation.objects.select_related("campaign")
    if request.GET.get("campaign", "").isdigit():
        qs = qs.filter(campaign_id=int(request.GET["campaign"]))
    if request.GET.get("status") in dict(DONATION_STATUS):
        qs = qs.filter(status=request.GET["status"])
    if request.GET.get("method") in dict(DONATION_METHODS):
        qs = qs.filter(method=request.GET["method"])
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(reference__icontains=q) | Q(phone__icontains=q) | Q(email__icontains=q))
    if request.GET.get("export") == "excel":
        rows = [[d.reference, timezone.localtime(d.created_at).strftime("%Y-%m-%d %H:%M"), d.campaign.title, d.name, d.email, d.phone, d.get_method_display(), d.get_status_display(), d.amount] for d in qs]
        log(request, "exported", "Donations", f"{len(rows)} rows to Excel")
        return excel(build_workbook("Donations", ["Reference", "Date", "Campaign", "Name", "Email", "Phone", "Method", "Status", "Amount TSh"], rows,
                                    notes=[f"Filters: {request.GET.urlencode() or 'none'}"], money_columns=(9,)), f"Donations {timezone.localdate():%Y-%m-%d}.xlsx")
    paid = Donation.objects.filter(status="paid")
    totals = {"raised": paid.aggregate(n=Sum("amount"))["n"] or 0, "gifts": paid.count(), "givers": paid.values("email", "name").distinct().count(),
              "open": sum(1 for c in Campaign.objects.filter(is_active=True) if not c.is_complete)}
    return render(request, "giving.html", {"campaigns": campaigns, "page": paginate(request, qs), "totals": totals, "statuses": DONATION_STATUS, "methods": DONATION_METHODS,
                                           "pledges_open": Pledge.objects.filter(status="open").count(), "can_banks": request.user.can("site")})


@super_only
def campaign_edit(request, pk=None):
    """Only the super admin creates and changes giving campaigns."""
    campaign = get_object_or_404(Campaign, pk=pk) if pk else None
    form = CampaignForm(request.POST or None, request.FILES or None, instance=campaign)
    if request.method == "POST" and form.is_valid():
        campaign = form.save()
        log(request, "changed" if pk else "created", f"Campaign: {campaign}", f"Goal TSh {campaign.goal:,}")
        messages.success(request, f"{campaign} saved.")
        return redirect("dashboard:giving")
    return render(request, "form_page.html", {"form": form, "title": f"Edit {campaign}" if campaign else "New campaign", "back": "dashboard:giving", "crumb": "Giving",
                                              "note": "A campaign shows on the website while it is open and stops showing once it reaches its goal."})


@staff_can("giving")
def pledges(request):
    """Pledges to pay later, at the office or by bank or mobile money. The team marks them received when the money arrives."""
    qs = Pledge.objects.select_related("campaign", "user", "closed_by")
    g = request.GET
    if g.get("campaign", "").isdigit():
        qs = qs.filter(campaign_id=int(g["campaign"]))
    if g.get("status") in dict(PLEDGE_STATUS):
        qs = qs.filter(status=g["status"])
    elif g.get("status") == "proof":
        qs = qs.filter(status="open", proof_at__isnull=False)
    if g.get("channel") in dict(PLEDGE_CHANNELS):
        qs = qs.filter(channel=g["channel"])
    q = g.get("q", "").strip()[:80]
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(reference__icontains=q) | Q(phone__icontains=q) | Q(email__icontains=q))
    if g.get("export") in ("excel", "pdf"):
        headers = ["Pledge ID", "Date", "Campaign", "Name", "Email", "Phone", "How", "Status", "Amount TSh"]
        rows = [[p.reference, timezone.localtime(p.created_at).strftime("%Y-%m-%d %H:%M"), p.campaign.title, p.name, p.email, p.phone,
                 p.get_channel_display(), p.get_status_display(), p.amount] for p in qs]
        log(request, "exported", "Pledges", f"{len(rows)} rows")
        title = f"Pledges {timezone.localdate():%Y-%m-%d}"
        if g["export"] == "excel":
            return excel(build_workbook("Pledges", headers, rows, notes=[f"Filters: {g.urlencode() or 'none'}"], money_columns=(9,)), f"{title}.xlsx")
        story = pdf_title("Pledges", f"{len(rows)} pledges. Waiting TSh {sum(r[8] for r in rows if r[7] == 'Waiting'):,}.")
        story.append(pdf_table([headers[:3] + headers[3:4] + headers[6:]] + [[r[0], r[1][:10], r[2], r[3], r[6], r[7], f"{r[8]:,}"] for r in rows],
                               [80, 70, 170, 150, 150, 70, 80], styles()))
        return pdf(build_pdf("Pledges", story, wide=True), f"{title}.pdf")
    waiting = Pledge.objects.filter(status="open")
    totals = {"waiting": waiting.aggregate(n=Sum("amount"))["n"] or 0, "open": waiting.count(),
              "office": waiting.filter(channel="office").count(), "transfer": waiting.filter(channel="transfer").count(),
              "proof": waiting.filter(proof_at__isnull=False).count()}
    return render(request, "pledges.html", {"page": paginate(request, qs), "totals": totals, "campaigns": Campaign.objects.all(),
                                            "statuses": PLEDGE_STATUS, "channels": PLEDGE_CHANNELS})


@staff_can("giving", "change")
def pledge_receive(request, pk):
    pledge = get_object_or_404(Pledge.objects.select_related("campaign"), pk=pk)
    if pledge.status != "open":
        messages.error(request, f"{pledge.reference} is already {pledge.get_status_display().lower()}.")
        return redirect("dashboard:pledges")
    form = PledgeReceiveForm(request.POST or None, initial={"amount": pledge.amount, "method": "cash" if pledge.channel == "office" else "bank"})
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        pledge, done = receive_pledge(pledge, request.user, data["method"], data["amount"], data["note"])
        if done:
            log(request, "changed", f"Pledge {pledge.reference}", f"Received TSh {data['amount']:,}, gift {pledge.donation.reference}")
            messages.success(request, f"{pledge.reference} received. {pledge.name} gets a receipt by email.")
        return redirect("dashboard:pledges")
    return render(request, "form_page.html", {"form": form, "title": f"Receive pledge {pledge.reference}", "back": "dashboard:pledges", "crumb": "Pledges",
                                              "note": f"{pledge.name} pledged {pledge.amount:,} TSh to {pledge.campaign.title}, {pledge.get_channel_display().lower()}. Saving records a paid gift and emails the receipt."})


@staff_can("giving")
def pledge_proof(request, pk):
    """The proof of payment a member sent for a pledge. Only staff who look after giving can open it."""
    pledge = get_object_or_404(Pledge, pk=pk)
    if not pledge.proof:
        raise Http404
    ext = pledge.proof.name.rsplit(".", 1)[-1].lower()
    kind = {"pdf": "application/pdf", "png": "image/png", "webp": "image/webp"}.get(ext, "image/jpeg")
    with pledge.proof.open("rb") as fh:
        response = HttpResponse(fh.read(), content_type=kind)
    response["Content-Disposition"] = f'inline; filename="{pledge.reference} proof.{ext}"'
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox"
    response["Cache-Control"] = "private, no-store"
    return response


@staff_can("giving", "change")
@require_POST
def pledge_cancel(request, pk):
    pledge = get_object_or_404(Pledge, pk=pk)
    if cancel_pledge(pledge, request.user):
        log(request, "changed", f"Pledge {pledge.reference}", "Cancelled")
        messages.success(request, f"{pledge.reference} cancelled.")
    return redirect("dashboard:pledges")


@staff_can("giving", "add")
def donation_record(request):
    form = DonationRecordForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        donation = form.save(commit=False)
        donation.status, donation.paid_at, donation.recorded_by = "paid", timezone.now(), request.user
        donation.save()
        log(request, "created", f"Donation {donation.reference}", f"TSh {donation.amount:,} by {donation.get_method_display()}")
        messages.success(request, f"Gift of TSh {donation.amount:,} recorded.")
        return redirect("dashboard:giving")
    return render(request, "form_page.html", {"form": form, "title": "Record a gift", "back": "dashboard:giving", "crumb": "Giving",
                                              "note": "For gifts paid by bank transfer, cash or mobile money to the office."})
