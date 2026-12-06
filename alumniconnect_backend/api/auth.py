from rest_framework import exceptions
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, BasePermission

from messaging.presence import touch

from .tokens import read_access


# ─────────────────────────────────────────────────────────────
# SIGN IN FOR THE APP
# Bearer tokens only. No cookies and no session, so the app never needs
# a CSRF token and a stolen browser cookie never opens the API.
# ─────────────────────────────────────────────────────────────
class BearerAuthentication(BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header.startswith(self.keyword + " "):
            return None
        session = read_access(header[len(self.keyword) + 1:].strip())
        if session is None:
            raise exceptions.AuthenticationFailed("Please sign in again.")
        request.app_session = session
        touch(session.user)
        return session.user, session

    def authenticate_header(self, request):
        return self.keyword


# What a member waiting for approval may still do from the apps.
PENDING_ALLOWED = {
    "api:signout", "api:signout_everywhere", "api:refresh", "api:me", "api:privacy", "api:password", "api:close_account",
    "api:post_like", "api:comment_like", "api:notifications_read", "api:notifications_clear", "api:notification_remove",
    "api:approval_ask", "api:push_device", "api:notify_prefs", "api:interests", "api:posts_seen", "api:post_fewer",
}
PENDING_NOTE = "You can view and like posts for now. You can do more once a class representative or an alumni admin approves you."


class IsMember(BasePermission):
    message = "This account has no member profile."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated and user.is_active and getattr(user, "profile", None) is not None and user.profile.member_id):
            return False
        if request.method in SAFE_METHODS or user.profile.approved:
            return True
        match = getattr(request, "resolver_match", None)
        if match and match.view_name in PENDING_ALLOWED:
            return True
        self.message = PENDING_NOTE
        raise PermissionDenied(PENDING_NOTE)
