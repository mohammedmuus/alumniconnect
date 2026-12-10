from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import Resolver404, resolve, reverse

OPEN_PATHS = ("/portal/join/", "/portal/google/", "/portal/verify/", "/portal/code/", "/portal/forgot/", "/portal/reset/",
              "/portal/manifest.webmanifest", "/portal/sw.js", "/portal/offline/", "/portal/signout/")


# What a member waiting for approval may still do: like, look after their own
# account and notifications, and ask their representatives again.
PENDING_ALLOWED = {
    "feed:like", "feed:comment_like", "feed:fewer", "feed:seen", "portal:interests", "portal:interests_later", "portal:profile_edit", "portal:settings", "portal:signout", "portal:approval_ask",
    "notifications:open", "notifications:remove", "notifications:clear",
}
PENDING_NOTE = "You can view and like posts for now. You can do more once a class representative or an alumni admin approves you."


def pending_blocked(request):
    """True when a member still waiting for approval tries to change something they may not."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return False
    profile = getattr(request.user, "profile", None)
    if profile is None or profile.approved:
        return False
    try:
        name = resolve(request.path_info).view_name
    except Resolver404:
        return False
    return name not in PENDING_ALLOWED


class MemberAreaMiddleware:
    """
    Server side wall around /portal/. A copied link opened by someone who is not
    signed in goes to sign in and comes back afterwards.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if path.startswith("/portal/") and path != "/portal/" and not path.startswith(OPEN_PATHS):
            user = request.user
            if not user.is_authenticated or not user.is_active:
                return redirect(f"{reverse('portal:signin')}?next={path}")
            if not hasattr(user, "profile"):
                return render(request, "portal_code.html", {"title": "No member profile", "lead": "This account has no member profile. Staff use the management area.", "closed": True}, status=403)
            if pending_blocked(request):
                if request.headers.get("x-requested-with") == "fetch" or "application/json" in request.headers.get("accept", ""):
                    return JsonResponse({"ok": False, "error": PENDING_NOTE, "pending": True}, status=403)
                messages.info(request, PENDING_NOTE)
                back = request.headers.get("referer", "")
                return redirect(back if back.startswith(request.build_absolute_uri("/portal/")) else reverse("portal:home"))
        return self.get_response(request)
