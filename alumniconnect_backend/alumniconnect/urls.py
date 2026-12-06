from django.conf import settings
from django.urls import include, path
from django.views.static import serve

urlpatterns = [
    path(f"{settings.MANAGEMENT_PATH}/", include(("dashboard.urls", "dashboard"), namespace="dashboard")),
    path("api/", include(("api.urls", "api"), namespace="api")),
    path("portal/hiring/", include(("hiring.urls", "hiring"), namespace="hiring")),
    path("portal/mentorship/", include(("mentorship.urls", "mentorship"), namespace="mentorship")),
    path("portal/event-management/", include(("eventdesk.urls", "eventdesk"), namespace="eventdesk")),
    path("portal/invites/", include(("scheduling.urls", "scheduling"), namespace="scheduling")),
    path("portal/tests/", include(("assessments.urls", "assessments"), namespace="assessments")),
    path("portal/posts/", include(("feed.urls", "feed"), namespace="feed")),
    path("portal/messages/", include(("messaging.urls", "messaging"), namespace="messaging")),
    path("portal/notifications/", include(("notifications.urls", "notifications"), namespace="notifications")),
    path("portal/network/", include(("network.urls", "network"), namespace="network")),
    path("portal/", include(("portal.urls", "portal"), namespace="portal")),
    path("", include(("website.urls", "website"), namespace="website")),
]

if settings.DEBUG:
    urlpatterns += [path("media/<path:path>", serve, {"document_root": settings.MEDIA_ROOT})]

handler400 = "website.views.error_400"
handler403 = "website.views.error_403"
handler404 = "website.views.error_404"
handler500 = "website.views.error_500"
