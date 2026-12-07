import logging
from pathlib import Path

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags

from siteconfig.models import SiteSettings

logger = logging.getLogger(__name__)
DEFAULT_LOGO = Path(settings.BASE_DIR) / "static" / "img" / "logo-email.png"


def _logo_bytes(site):
    try:
        if site.logo:
            with site.logo.open("rb") as handle:
                return handle.read()
    except (OSError, ValueError):
        pass
    return DEFAULT_LOGO.read_bytes() if DEFAULT_LOGO.exists() else None


class BrandedEmail(EmailMultiAlternatives):
    """HTML email with the logo carried inside as an inline image, so it shows without loading anything."""

    def __init__(self, *args, logo=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.logo = logo

    def _add_bodies(self, msg):
        super()._add_bodies(msg)
        if self.logo:
            html = msg.get_body(preferencelist=("html",))
            if html is not None:
                html.add_related(self.logo, maintype="image", subtype="png", cid="<logo>", disposition="inline", filename="logo.png")


def send_branded(to, subject, template, context=None, attachments=None, fail_silently=True, reply_to=None):
    """
    Every automated email goes through here so they all share one layout:
    maroon header with the logo, a brass rule, a white card and the footer.
    The logo travels inside the email as an inline image.
    """
    site = SiteSettings.load()
    recipients = [to] if isinstance(to, str) else list(to)
    ctx = {"site": site, "site_url": settings.SITE_URL, "subject": subject, **(context or {})}
    html = render_to_string(f"emails/{template}.html", ctx)
    message = BrandedEmail(
        subject=subject,
        body=strip_tags(html).strip(),
        from_email=f"{site.sender_name} <{settings.DEFAULT_FROM_EMAIL.split('<')[-1].rstrip('>')}>",
        to=recipients,
        reply_to=[reply_to or site.reply_to],
        logo=_logo_bytes(site),
    )
    message.attach_alternative(html, "text/html")
    for name, data, mimetype in attachments or []:
        message.attach(name, data, mimetype)
    try:
        message.send()
        return True
    except Exception:
        logger.exception("Email to %s failed", recipients)
        if not fail_silently:
            raise
        return False
