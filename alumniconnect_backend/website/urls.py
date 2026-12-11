from django.urls import path

from events import tasks as event_tasks
from giving import tasks

from . import views

app_name = "website"

urlpatterns = [
    path("", views.home, name="home"),
    path("sw.js", views.retired_worker, name="retired_worker"),
    path("events/<slug:slug>/", views.event_detail, name="event_detail"),
    path("blog/<slug:slug>/", views.blog_detail, name="blog_detail"),
    path("give/<slug:slug>/", views.campaign_detail, name="campaign_detail"),
    path("give/pledge/<uuid:pk>/", views.pledge_done, name="pledge_done"),
    path("give/pledge/paid/<str:token>/", views.pledge_paid, name="pledge_paid"),
    path("give/pay/<uuid:pk>/", views.payment_status, name="payment_status"),
    path("give/pay/<uuid:pk>/status/", views.payment_status_json, name="payment_status_json"),
    path("give/pay/<uuid:pk>/test/", views.payment_test_complete, name="payment_test_complete"),
    path("give/azampay/callback/<str:token>/", views.azampay_callback, name="azampay_callback"),
    path("give/selcom/return/<uuid:pk>/", views.selcom_return, name="selcom_return"),
    path("give/selcom/webhook/<str:token>/", views.selcom_webhook, name="selcom_webhook"),
    path("contact/", views.contact, name="contact"),
    path("ticket/<str:code>/", views.ticket_check, name="ticket_check"),
    path("tasks/pledge-reminders/<str:key>/", tasks.pledge_reminders, name="pledge_reminders_task"),
    path("tasks/event-followups/<str:key>/", event_tasks.event_followups, name="event_followups_task"),
    path("privacy/", views.privacy, name="privacy"),
    path("terms/", views.terms, name="terms"),
    path("community-rules/", views.community, name="community"),
    path("child-safety/", views.child_safety, name="child_safety"),
    path("delete-account/", views.delete_account, name="delete_account"),
    path("robots.txt", views.robots_txt, name="robots"),
    path("sitemap.xml", views.sitemap_xml, name="sitemap"),
    path("llms.txt", views.llms_txt, name="llms"),
    path(".well-known/security.txt", views.security_txt, name="security_txt"),
]
