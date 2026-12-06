from django.utils import timezone

from alumniconnect.branding import Paragraph, Spacer, build_pdf, pdf_table, pdf_title, styles


def receipt_pdf(donation):
    s = styles()
    paid = timezone.localtime(donation.paid_at or donation.created_at).strftime("%d %b %Y %H:%M")
    rows = [
        ["Item", "Details"],
        ["Campaign", donation.campaign.title],
        ["Given by", donation.name],
        ["Amount", f"TSh {donation.amount:,}"],
        ["Method", donation.get_method_display()],
        ["Reference", donation.reference],
        ["Date", paid],
    ]
    story = pdf_title("Receipt", f"Reference {donation.reference}")
    story += [pdf_table(rows, [150, 340], s), Spacer(1, 18), Paragraph("Thank you for giving through Alumni Connect.", s["body"])]
    return build_pdf(f"Receipt {donation.reference}", story)


def event_receipt_pdf(payment):
    """Receipt for an event fee paid through Alumni Connect."""
    s = styles()
    reg = payment.registration
    paid = timezone.localtime(payment.completed_at or payment.created_at).strftime("%d %b %Y %H:%M")
    reference = payment.provider_reference or payment.external_id
    rows = [
        ["Item", "Details"],
        ["Event", reg.event.title],
        ["Paid by", reg.name or (reg.user.get_full_name() if reg.user_id else "")],
        ["Amount", f"TSh {payment.amount:,}"],
        ["Method", payment.get_gateway_display()],
        ["Reference", reference],
        ["Ticket code", reg.ticket_code],
        ["Date", paid],
    ]
    story = pdf_title("Receipt", f"Reference {reference}")
    story += [pdf_table(rows, [150, 340], s), Spacer(1, 18), Paragraph("Thank you. Show your ticket code at the entrance.", s["body"])]
    return build_pdf(f"Receipt {reference}", story)
