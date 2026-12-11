from datetime import datetime, time as dtime

from django import forms
from django.contrib import messages
from django.db.models import Count, Q, Sum
from django.http import QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from alumniconnect.branding import build_pdf, build_workbook, pdf_table, pdf_title, styles
from audit.utils import log
from events.followup import thank, thank_many
from events.models import EVENT_STATUS, PAYMENT_STATUS, Event, EventPayout, EventType, Registration
from events.notify import event_reviewed, payout_sent, remind_reps
from notifications.models import notify

from .access import excel, paginate, pdf, staff_can
from .forms import DateTimeInput, EventForm, EventTypeForm, RegistrationForm


def _date(value, end=False):
    try:
        day = datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
    return timezone.make_aware(datetime.combine(day, dtime.max if end else dtime.min))


# ─────────────────────────────────────────────────────────────
# EVENTS
# ─────────────────────────────────────────────────────────────
@staff_can("events")
def event_list(request):
    now = timezone.now()
    tab = request.GET.get("tab", "upcoming")
    qs = Event.objects.select_related("event_type", "created_by").annotate(regs=Count("registrations"))
    if tab == "review":
        qs = qs.filter(status="pending").order_by("created_at")
    elif tab == "upcoming":
        qs = qs.filter(status="published", starts_at__gte=now)
    elif tab == "past":
        qs = qs.filter(starts_at__lt=now).order_by("-starts_at")
    if request.GET.get("type", "").isdigit():
        qs = qs.filter(event_type_id=int(request.GET["type"]))
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(place__icontains=q))
    tabs = [("review", "Waiting for review", Event.objects.filter(status="pending").count()), ("upcoming", "Upcoming", None), ("past", "Past", None), ("all", "All", None)]
    return render(request, "events.html", {"page": paginate(request, qs), "tab": tab, "tabs": tabs, "types": EventType.objects.all()})


@staff_can("events", "change")
def event_edit(request, pk=None):
    event = get_object_or_404(Event, pk=pk) if pk else None
    if event is None and not request.user.can("events", "add"):
        return render(request, "denied.html", status=403)
    form = EventForm(request.POST or None, request.FILES or None, instance=event)
    if request.method == "POST" and form.is_valid():
        created = event is None
        event = form.save(commit=False)
        if created:
            event.created_by = request.user
            event.reviewed_by, event.reviewed_at = request.user, timezone.now()
        event.apply_review_rule(by_staff=True)
        event.save()
        log(request, "created" if created else "changed", f"Event: {event}", "Published" if created else "Details updated")
        remind_reps(event)
        messages.success(request, "Event published." if created else "Event saved.")
        return redirect("dashboard:events")
    delete_url = reverse("dashboard:event_delete", args=[event.pk]) if event and request.user.can("events", "delete") else ""
    return render(request, "form_page.html", {"form": form, "title": f"Edit {event}" if event else "New event", "back": "dashboard:events", "crumb": "Events", "event": event,
                                              "delete_url": delete_url})


@staff_can("events", "delete")
@require_POST
def event_delete(request, pk):
    """Deletes an event. Events with money paid are kept for the records and can only be cancelled."""
    event = get_object_or_404(Event, pk=pk)
    if event.registrations.filter(payment_status="paid").exists():
        messages.error(request, "People have paid for this event, so it is kept for the records. Cancel it instead.")
        return redirect("dashboard:event_edit", pk=pk)
    title = event.title
    if event.status != "cancelled" and event.is_upcoming:
        for reg in event.registrations.select_related("user").exclude(user=None):
            notify(reg.user, "event", f"{title} is cancelled.", reverse("portal:events"), email_subject=f"{title} is cancelled",
                   email_lines=[f"{title} on {timezone.localtime(event.starts_at):%d %B %Y} is cancelled."])
    event.delete()
    log(request, "deleted", f"Event: {title}")
    messages.success(request, f"{title} deleted.")
    return redirect("dashboard:events")


@staff_can("events", "change")
@require_POST
def event_review(request, pk):
    event = get_object_or_404(Event, pk=pk)
    decision = request.POST.get("decision")
    note = request.POST.get("note", "").strip()[:240]
    if decision == "approve":
        event.status = "published"
    elif decision == "reject":
        if not note:
            messages.error(request, "Add a short reason so the member knows what to change.")
            return redirect("dashboard:events")
        event.status = "rejected"
    elif decision == "cancel":
        event.status = "cancelled"
    else:
        return redirect("dashboard:events")
    event.review_note, event.reviewed_by, event.reviewed_at = note, request.user, timezone.now()
    event.save(update_fields=["status", "review_note", "reviewed_by", "reviewed_at", "updated_at"])
    log(request, "changed", f"Event: {event}", f"Status {event.get_status_display()}" + (f". {note}" if note else ""))
    event_reviewed(event)
    messages.success(request, {"approve": "Event approved and published.", "reject": "Event sent back to the member.", "cancel": "Event cancelled."}[decision])
    return redirect(request.POST.get("back") or "dashboard:events")


@staff_can("events")
def event_types(request):
    return render(request, "event_types.html", {"types": EventType.objects.annotate(n=Count("events"))})


@staff_can("events", "change")
def event_type_edit(request, pk=None):
    kind = get_object_or_404(EventType, pk=pk) if pk else None
    form = EventTypeForm(request.POST or None, instance=kind)
    if request.method == "POST" and form.is_valid():
        kind = form.save()
        log(request, "changed" if pk else "created", f"Event kind: {kind}", kind.statuses)
        messages.success(request, f"{kind} saved.")
        return redirect("dashboard:event_types")
    return render(request, "form_page.html", {"form": form, "title": f"Edit {kind}" if kind else "New event kind", "back": "dashboard:event_types",
                                              "crumb": "Events / Kinds", "note": "Statuses are what staff mark on each registration, for example Pending, Collected, Not collected for a distribution."})


# ─────────────────────────────────────────────────────────────
# REGISTRATIONS
# ─────────────────────────────────────────────────────────────
def _registrations(request, event):
    qs = event.registrations.all()
    status = request.GET.get("status", "")
    if status:
        qs = qs.filter(status=status)
    pay = request.GET.get("pay", "")
    if pay:
        qs = qs.filter(payment_status=pay)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(phone__icontains=q) | Q(member_id__icontains=q) | Q(ticket_code__icontains=q) | Q(email__icontains=q))
    return qs.order_by("name")


@staff_can("events")
def registrations(request, pk):
    event = get_object_or_404(Event.objects.select_related("event_type"), pk=pk)
    qs = _registrations(request, event)
    export = request.GET.get("export")
    if export in ("excel", "pdf"):
        rows = list(qs)
        headers = ["Name", "Member ID", "Phone", "People", "Status"] + (["Payment", "Paid TSh", "Reference"] if event.is_paid else []) + ["Ticket"]
        data = [[r.name, r.member_id, r.phone, r.people, r.status] + ([r.get_payment_status_display(), r.amount, r.payment_reference] if event.is_paid else []) + [r.ticket_code] for r in rows]
        log(request, "exported", f"Registrations: {event}", f"{len(rows)} rows to {export.upper()}")
        title = f"{event.title} registrations"
        if export == "excel":
            return excel(build_workbook("Registrations", headers, data, notes=[event.title, timezone.localtime(event.starts_at).strftime("%d %b %Y %H:%M"), f"Filters: {request.GET.urlencode() or 'none'}"],
                                        money_columns=(7,) if event.is_paid else ()), f"{title}.xlsx")
        s = styles()
        counts = ", ".join(f"{k}: {v}" for k, v in qs.values_list("status").annotate(n=Count("id")).order_by())
        meta = f"{timezone.localtime(event.starts_at).strftime('%d %b %Y, %H:%M')}. {event.place}. {len(rows)} registrations. {counts}"
        widths = [150, 80, 90, 45, 80] + ([70, 70, 90] if event.is_paid else []) + [70]
        scale = 785 / sum(widths)
        story = pdf_title(title, meta) + [pdf_table([headers] + [[str(v) for v in row] for row in data], [w * scale for w in widths], s)]
        return pdf(build_pdf(title, story, wide=True), f"{title}.pdf")
    summary = list(event.registrations.values("status").annotate(n=Count("id"), people=Sum("people")).order_by("status"))
    context = {
        "event": event, "by_school": f"event-{event.pk}", "page": paginate(request, qs, 50), "statuses": event.event_type.status_list, "summary": summary,
        "pay_statuses": PAYMENT_STATUS if event.is_paid else [], "total": event.registrations.count(),
        "collected": event.registrations.filter(payment_status="paid").aggregate(n=Sum("amount"))["n"] or 0,
    }
    return render(request, "registrations.html", context)


@staff_can("events", "change")
@require_POST
def registrations_bulk(request, pk):
    event = get_object_or_404(Event.objects.select_related("event_type"), pk=pk)
    status = request.POST.get("status", "")
    ids = request.POST.getlist("ids")
    if status not in event.event_type.status_list or not ids:
        messages.error(request, "Choose people and a status.")
    else:
        count = event.registrations.filter(pk__in=ids).update(status=status, updated_at=timezone.now())
        thank_many(event.registrations.filter(pk__in=ids, status=event.event_type.done_status, thanked_at__isnull=True).select_related("user", "event__event_type"))
        log(request, "changed", f"Registrations: {event}", f"{count} marked {status}")
        messages.success(request, f"{count} {'person' if count == 1 else 'people'} marked {status}.")
    query = QueryDict(request.POST.get("qs", "").lstrip("?")).urlencode()
    return redirect(f"{reverse('dashboard:registrations', args=[event.pk])}{'?' + query if query else ''}")


@staff_can("events", "change")
def registration_edit(request, pk, rid=None):
    event = get_object_or_404(Event.objects.select_related("event_type"), pk=pk)
    reg = get_object_or_404(Registration, pk=rid, event=event) if rid else None
    form = RegistrationForm(request.POST or None, instance=reg, event=event, initial=None if reg else {"status": event.event_type.status_list[0]})
    if request.method == "POST" and form.is_valid():
        reg = form.save(commit=False)
        reg.event = event
        if rid is None:
            reg.added_by_staff = True
        if not event.is_paid:
            reg.payment_status = "none"
        reg.save()
        thank(reg)
        log(request, "changed" if rid else "created", f"Registration: {reg.name}", f"{event}. {reg.status}")
        messages.success(request, f"{reg.name} saved.")
        return redirect("dashboard:registrations", pk=event.pk)
    return render(request, "form_page.html", {"form": form, "title": f"Edit {reg.name}" if reg else "Add person", "back_url": reverse("dashboard:registrations", args=[event.pk]),
                                              "crumb": f"Events / {event.title}"})


# ─────────────────────────────────────────────────────────────
# REPORT
# ─────────────────────────────────────────────────────────────
@staff_can("events")
def events_report(request):
    qs = Event.objects.select_related("event_type")
    start, end = _date(request.GET.get("from")), _date(request.GET.get("to"), end=True)
    if start:
        qs = qs.filter(starts_at__gte=start)
    if end:
        qs = qs.filter(starts_at__lte=end)
    if request.GET.get("type", "").isdigit():
        qs = qs.filter(event_type_id=int(request.GET["type"]))
    if request.GET.get("status") in dict(EVENT_STATUS):
        qs = qs.filter(status=request.GET["status"])
    qs = qs.annotate(
        regs=Count("registrations", distinct=True),
        people=Sum("registrations__people"),
        paid=Sum("registrations__amount", filter=Q(registrations__payment_status="paid")),
    ).order_by("starts_at")
    rows = list(qs)
    totals = {"events": len(rows), "regs": sum(r.regs for r in rows), "people": sum(r.people or 0 for r in rows), "paid": sum(r.paid or 0 for r in rows)}
    by_type = {}
    for r in rows:
        item = by_type.setdefault(r.event_type.name, {"events": 0, "people": 0})
        item["events"] += 1
        item["people"] += r.people or 0
    export = request.GET.get("export")
    if export in ("excel", "pdf"):
        headers = ["Date", "Event", "Kind", "Place", "Status", "Registrations", "People", "Paid TSh"]
        data = [[timezone.localtime(r.starts_at).strftime("%Y-%m-%d %H:%M"), r.title, r.event_type.name, r.place, r.get_status_display(), r.regs, r.people or 0, r.paid or 0] for r in rows]
        log(request, "exported", "Events report", f"{len(rows)} events to {export.upper()}")
        if export == "excel":
            return excel(build_workbook("Events report", headers, data, notes=[f"Filters: {request.GET.urlencode() or 'none'}"], money_columns=(8,)), f"Events report {timezone.localdate():%Y-%m-%d}.xlsx")
        meta = f"{totals['events']} events, {totals['regs']} registrations, {totals['people']} people, TSh {totals['paid']:,} paid"
        story = pdf_title("Events report", meta) + [pdf_table([headers] + [[str(v) if not isinstance(v, int) or i < 5 else f"{v:,}" for i, v in enumerate(row)] for row in data], [80, 190, 80, 130, 75, 75, 60, 75], styles())]
        return pdf(build_pdf("Events report", story, wide=True), f"Events report {timezone.localdate():%Y-%m-%d}.pdf")
    return render(request, "events_report.html", {"rows": rows, "totals": totals, "by_type": by_type, "types": EventType.objects.all(), "statuses": EVENT_STATUS})


# ─────────────────────────────────────────────────────────────
# PAYOUTS
# Fees for a member's event are paid into the alumni account and sent
# on to the organiser. Each transfer is recorded and the organiser told.
# ─────────────────────────────────────────────────────────────
class PayoutForm(forms.ModelForm):
    class Meta:
        model = EventPayout
        fields = ["amount", "method", "sent_to", "reference", "paid_at", "note"]
        widgets = {"paid_at": DateTimeInput()}
        labels = {"amount": "Amount in TSh", "method": "Sent by", "paid_at": "Sent on"}


@staff_can("events", "change")
def event_payouts(request, pk):
    event = get_object_or_404(Event, pk=pk, payment_mode="azampay")
    initial = {"method": event.organiser_network, "sent_to": event.organiser_number, "amount": max(event.collected - event.paid_out, 0) or None}
    form = PayoutForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        if form.cleaned_data["amount"] > event.collected - event.paid_out:
            form.add_error("amount", "That is more than what is left to send.")
        else:
            payout = form.save(commit=False)
            payout.event, payout.by = event, request.user
            payout.save()
            log(request, "payment", f"Event: {event}", f"Payout TSh {payout.amount:,}, reference {payout.reference}")
            payout_sent(payout)
            messages.success(request, "Payout recorded. The organiser is told.")
            return redirect("dashboard:event_payouts", pk=event.pk)
    return render(request, "event_payouts.html", {"event": event, "form": form, "payouts": event.payouts.select_related("by"),
                                                  "collected": event.collected, "paid_out": event.paid_out, "left": max(event.collected - event.paid_out, 0)})
