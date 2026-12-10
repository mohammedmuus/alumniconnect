from django.urls import path

from feed import reels

from . import views
from . import views_approvals as ap
from . import views_auth as auth
from . import views_events as ev
from . import views_jobs as jb
from . import views_saved as sv
from . import views_mentoring as mt

app_name = "portal"

urlpatterns = [
    path("", views.root, name="signin"),
    path("join/", auth.join, name="join"),
    path("verify/", auth.verify, name="verify"),
    path("code/", auth.code_signin, name="code"),
    path("google/", auth.google_start, name="google_start"),
    path("google/back/", auth.google_back, name="google_back"),
    path("forgot/", auth.forgot, name="forgot"),
    path("reset/", auth.reset, name="reset"),
    path("signout/", auth.signout, name="signout"),
    path("manifest.webmanifest", views.manifest, name="manifest"),
    path("sw.js", views.service_worker, name="sw"),
    path("offline/", views.offline, name="offline"),

    path("home/", views.home, name="home"),
    path("profile/", views.me, name="me"),
    path("search/", views.search, name="search"),
    path("profile/edit/", views.profile_edit, name="profile_edit"),
    path("profile/card.<str:kind>", views.my_card, name="my_card"),
    path("settings/", views.account_settings, name="settings"),
    path("settings/interests/", views.interests, name="interests"),
    path("settings/interests/later/", views.interests_later, name="interests_later"),
    path("tour/done/", views.tour_done, name="tour_done"),
    path("reels/", reels.reels_view, name="reels"),
    path("giving/", views.giving, name="giving"),
    path("settings/turn-on/<str:what>/", mt.switch_on, name="switch_on"),
    path("members/<uuid:public_id>/", views.member_view, name="member"),
    path("members/<uuid:public_id>/photos/", views.member_photos_page, name="member_photos"),

    path("events/", ev.events, name="events"),
    path("events/new/", ev.event_form, name="event_new"),
    path("events/<slug:slug>/", ev.events, name="event"),
    path("events/<slug:slug>/edit/", ev.event_form, name="event_edit"),
    path("events/<slug:slug>/cancel/", ev.event_cancel, name="event_cancel"),
    path("events/<slug:slug>/delete/", ev.event_delete, name="event_delete"),
    path("events/<slug:slug>/people/", ev.event_people, name="event_people"),
    path("events/<slug:slug>/register/", ev.register, name="event_register"),
    path("events/<slug:slug>/pay/", ev.event_pay, name="event_pay"),
    path("events/<slug:slug>/unregister/", ev.cancel, name="event_unregister"),
    path("events/<slug:slug>/reference/", ev.reference, name="event_reference"),
    path("events/<slug:slug>/ticket/", ev.ticket, name="ticket"),
    path("events/<slug:slug>/ticket.png", ev.ticket_qr, name="ticket_qr"),
    path("events/<slug:slug>/calendar.ics", ev.calendar_file, name="event_ics"),
    path("pay/<uuid:pk>/", ev.pay, name="pay"),
    path("pay/<uuid:pk>/status/", ev.pay_status, name="pay_status"),
    path("pay/<uuid:pk>/test/", ev.pay_test, name="pay_test"),

    path("jobs/", jb.jobs, name="jobs"),
    path("saved/", sv.saved, name="saved"),
    path("approvals/", ap.approvals, name="approvals"),
    path("approvals/ask/", ap.approval_ask, name="approval_ask"),
    path("approvals/<uuid:public_id>/approve/", ap.approval_give, name="approval_give"),
    path("cv/remove/", jb.cv_forget, name="cv_forget"),
    path("saved/folders/new/", sv.folder_new, name="folder_new"),
    path("saved/folders/<int:pk>/", sv.folder_edit, name="folder_edit"),
    path("saved/move/", sv.saved_move, name="saved_move"),
    path("jobs/new/", jb.job_form, name="job_new"),
    path("jobs/<int:pk>/", jb.jobs, name="job"),
    path("jobs/<int:pk>/edit/", jb.job_form, name="job_edit"),
    path("jobs/<int:pk>/toggle/", jb.job_toggle, name="job_toggle"),
    path("jobs/<int:pk>/delete/", jb.job_delete, name="job_delete"),
    path("jobs/<int:pk>/save/", jb.job_save, name="job_save"),
    path("jobs/<int:pk>/apply/", jb.job_apply, name="job_apply"),
    path("jobs/<int:pk>/withdraw/", jb.job_withdraw, name="job_withdraw"),
    path("jobs/<int:pk>/applicants/", jb.applicants, name="job_applicants"),
    path("jobs/cv/<int:pk>/", jb.cv_file, name="job_cv"),

    path("mentoring/", mt.mentoring, name="mentoring"),
    path("mentoring/sessions/", mt.sessions, name="mentoring_sessions"),
    path("mentoring/offer/", mt.offer, name="mentor_offer"),
    path("mentoring/offer/stop/", mt.offer_stop, name="mentor_offer_stop"),
    path("mentoring/ask/<uuid:public_id>/", mt.ask, name="mentor_ask"),
    path("mentoring/requests/<int:pk>/<str:action>/", mt.answer, name="mentor_answer"),
    path("mentoring/sent/<int:pk>/withdraw/", mt.withdraw, name="mentor_withdraw"),
]
