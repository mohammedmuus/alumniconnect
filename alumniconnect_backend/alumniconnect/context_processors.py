from django.conf import settings

from siteconfig.models import SiteSettings


def site(request):
    return {
        "site": SiteSettings.load(),
        "site_url": settings.SITE_URL,
        "csp_nonce": getattr(request, "csp_nonce", ""),
        "management_path": settings.MANAGEMENT_PATH,
        "debug_mode": settings.DEBUG,
    }
