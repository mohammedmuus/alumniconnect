from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from alumniconnect.branding import build_pdf, build_workbook, pdf_table, pdf_title, styles
from alumniconnect.queries import keep, match_list
from dashboard.access import excel, pdf
from events.models import Event

LIVE = ~Q(registrations__payment_status="failed")


def organises(user):
    return user.is_superuser or Event.objects.filter(created_by=user).exists()


def _events(user):
    """The organiser's events with registration and money totals."""
    return (Event.objects.filter(created_by=user).select_related("event_type")
            .annotate(regs=Count("registrations", filter=LIVE, distinct=True),
                      people=Sum("registrations__people", filter=LIVE),
                      paid=Sum("registrations__amount", filter=Q(registrations__payment_status="paid")),
                      owed=Sum("registrations__amount", filter=Q(registrations__payment_status="pending")))
            .order_by("-starts_at"))


def _mine(request, slug):
    qs = Event.objects.select_related("event_type")
    if not request.user.is_superuser:
        qs = qs.filter(created_by=request.user)
    return get_object_or_404(qs, slug=slug)


def _tsh(n):
    return f"{n or 0:,} TSh"


# ─────────────────────────────────────────────────────────────
# EVENT MANAGEMENT HOME
# ─────────────────────────────────────────────────────────────
def home(request):
    if not organises(request.user):
        return render(request, "eventdesk_empty.html", {"nav_key": "eventdesk"})
    events = list(_events(request.user))
    now = timezone.now()
    q = request.GET.get("q", "").strip()[:80]
    shown = Paginator(match_list(events, q, lambda e: f"{e.title} {e.place}"), 12).get_page(request.GET.get("page"))
    totals = {
        "events": len(events),
        "upcoming": sum(1 for e in events if e.status in ("published", "pending") and e.is_upcoming),
        "people": sum(e.people or 0 for e in events),
        "paid": sum(e.paid or 0 for e in events),
        "owed": sum(e.owed or 0 for e in events),
    }
    return render(request, "eventdesk_home.html", {"events": shown, "any_events": bool(events), "page": shown, "q": q, "keep": keep(q=q),
                                                   "totals": totals, "now": now, "nav_key": "eventdesk"})


def summary_export(request, kind):
    if not organises(request.user):
        raise Http404()
    events = list(_events(request.user))
    headers = ["Event", "Date", "Status", "Fee (TSh)", "Registrations", "People", "Paid (TSh)", "Waiting (TSh)"]
    data = [[e.title, timezone.localtime(e.starts_at).strftime("%d %b %Y"), e.get_status_display(), e.fee, e.regs, e.people or 0, e.paid or 0, e.owed or 0] for e in events]
    title = "My events report"
    if kind == "excel":
        return excel(build_workbook("Events", headers, data, notes=[f"Organiser: {request.user.get_full_name()}"], money_columns=(6, 7, 8)), f"{title}.xlsx")
    if kind != "pdf":
        raise Http404()
    paid, owed = sum(r[6] for r in data), sum(r[7] for r in data)
    story = pdf_title(title, f"{request.user.get_full_name()}. {len(data)} event{'s' if len(data) != 1 else ''}. Paid {_tsh(paid)}, waiting {_tsh(owed)}.")
    rows = [headers] + [[r[0], r[1], r[2], f"{r[3]:,}", str(r[4]), str(r[5]), f"{r[6]:,}", f"{r[7]:,}"] for r in data]
    story.append(pdf_table(rows, [200, 75, 95, 70, 75, 55, 85, 85], styles()))
    return pdf(build_pdf(title, story, wide=True), f"{title}.pdf")


# ─────────────────────────────────────────────────────────────
# ONE EVENT
# ─────────────────────────────────────────────────────────────
def _summary(event):
    regs = event.registrations.all()
    live = regs.exclude(payment_status="failed")
    money = {row["payment_status"]: row for row in regs.values("payment_status").annotate(n=Count("id"), amount=Sum("amount"), people=Sum("people"))}
    by_status = list(live.values("status").annotate(n=Count("id"), people=Sum("people")).order_by("-n"))
    people = live.aggregate(n=Sum("people"))["n"] or 0
    return {
        "regs": live.count(), "people": people,
        "paid": money.get("paid", {}).get("amount") or 0, "paid_n": money.get("paid", {}).get("n") or 0,
        "owed": money.get("pending", {}).get("amount") or 0, "owed_n": money.get("pending", {}).get("n") or 0,
        "failed_n": money.get("failed", {}).get("n") or 0,
        "expected": (live.aggregate(a=Sum("amount"))["a"] or 0) if event.is_paid else 0,
        "by_status": by_status,
        "fill": min(100, round(people * 100 / event.capacity)) if event.capacity else None,
        "collected_pct": 0,
    }


def event(request, slug):
    ev = _mine(request, slug)
    s = _summary(ev)
    if s["expected"]:
        s["collected_pct"] = min(100, round(s["paid"] * 100 / s["expected"]))
    rows = ev.registrations.select_related("user").order_by("-created_at")
    q = (request.GET.get("q") or "").strip()[:60]
    pay = request.GET.get("pay", "")
    if q:
        rows = rows.filter(Q(name__icontains=q) | Q(member_id__icontains=q) | Q(ticket_code__iexact=q) | Q(phone__icontains=q))
    if pay in ("paid", "pending", "failed"):
        rows = rows.filter(payment_status=pay)
    page = Paginator(rows, 30).get_page(request.GET.get("page"))
    keep = urlencode({k: v for k, v in (("q", q), ("pay", pay)) if v})
    return render(request, "eventdesk_event.html", {"event": ev, "s": s, "rows": page.object_list, "page": page, "keep": keep, "q": q, "pay": pay,
                                                    "nav_key": "eventdesk"})


def _people(ev):
    headers = ["Name", "Member ID", "Phone", "Email", "People", "Status", "Ticket", "Registered"]
    data = [[r.name, r.member_id or "Guest", r.phone, r.email, r.people, r.status, r.ticket_code, timezone.localtime(r.created_at).strftime("%d %b %Y %H:%M")]
            for r in ev.registrations.exclude(payment_status="failed").order_by("name")]
    return headers, data


def people_export(request, slug, kind):
    ev = _mine(request, slug)
    headers, data = _people(ev)
    title = f"{ev.title} registrations"
    when = timezone.localtime(ev.starts_at).strftime("%d %B %Y, %H:%M")
    if kind == "excel":
        return excel(build_workbook("Registrations", headers, data, notes=[ev.title, when, ev.place]), f"{title}.xlsx")
    if kind != "pdf":
        raise Http404()
    total = sum(r[4] for r in data)
    story = pdf_title(title, f"{when}. {ev.place}. {len(data)} registration{'s' if len(data) != 1 else ''}, {total} {'person' if total == 1 else 'people'}.")
    story.append(pdf_table([headers] + [[str(v) for v in r] for r in data], [130, 70, 85, 150, 45, 90, 60, 95], styles()))
    return pdf(build_pdf(title, story, wide=True), f"{title}.pdf")


def payments_export(request, slug, kind):
    ev = _mine(request, slug)
    if not ev.is_paid:
        raise Http404()
    headers = ["Name", "Member ID", "Phone", "People", "Amount (TSh)", "Payment", "Reference", "Date"]
    data = [[r.name, r.member_id or "Guest", r.phone, r.people, r.amount, r.get_payment_status_display(), r.payment_reference,
             timezone.localtime(r.updated_at).strftime("%d %b %Y %H:%M")] for r in ev.registrations.order_by("payment_status", "name")]
    s = _summary(ev)
    title = f"{ev.title} payments"
    meta = f"Fee {_tsh(ev.fee)} per person. {ev.get_payment_mode_display()}. Paid {_tsh(s['paid'])} from {s['paid_n']}; waiting {_tsh(s['owed'])} from {s['owed_n']}."
    if kind == "excel":
        return excel(build_workbook("Payments", headers, data, notes=[ev.title, meta], money_columns=(5,)), f"{title}.xlsx")
    if kind != "pdf":
        raise Http404()
    story = pdf_title(title, meta)
    story.append(pdf_table([headers] + [[r[0], r[1], r[2], str(r[3]), f"{r[4]:,}", r[5], r[6], r[7]] for r in data], [140, 70, 90, 45, 80, 110, 110, 95], styles()))
    return pdf(build_pdf(title, story, wide=True), f"{title}.pdf")
