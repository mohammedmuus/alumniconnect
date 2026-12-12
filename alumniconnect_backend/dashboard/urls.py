from django.urls import path

from website.views import ticket_check

from . import views_auth as auth
from . import views_cohorts as cohorts
from . import views_applications as applications
from . import views_approvals as approvals
from . import views_content as content
from . import views_events as events
from . import views_interests as interests
from . import views_members as members
from . import views_messages as inbox
from . import views_platform as platform
from . import views_posts as posts
from . import views_work as work

app_name = "dashboard"

urlpatterns = [
    path("login/", auth.login_view, name="login"),
    path("code/", auth.code_view, name="code"),
    path("logout/", auth.logout_view, name="logout"),
    path("password/<uidb64>/<token>/", auth.set_password_view, name="set_password"),

    path("", members.overview, name="overview"),
    path("members/", members.member_list, name="members"),
    path("members/schools/", cohorts.members_by_school, name="members_by_school"),
    path("members/new/", members.member_add, name="member_add"),
    path("members/invite/", members.member_invite, name="member_invite"),
    path("members/bulk/", members.member_bulk, name="member_bulk"),
    path("members/reports/", members.member_reports, name="member_reports"),
    path("members/<int:pk>/", members.member_detail, name="member_detail"),
    path("members/<int:pk>/card.<str:kind>", members.member_card, name="member_card"),
    path("schools/", members.school_list, name="schools"),
    path("ticket/<str:code>/", ticket_check, name="ticket_check"),
    path("lists/<str:source>/", cohorts.cohort_schools, name="cohort_schools"),
    path("lists/<str:source>/<int:school>/", cohorts.cohort_years, name="cohort_years"),
    path("lists/<str:source>/<int:school>/<int:year>/", cohorts.cohort_people, name="cohort_people"),
    path("approvals/", approvals.approvals, name="approvals"),
    path("approvals/<int:pk>/", approvals.approval_school, name="approval_school"),
    path("approvals/<int:pk>/<int:year>/", approvals.approval_year, name="approval_year"),
    path("approvals/<int:pk>/<int:year>/action/", approvals.approval_year_action, name="approval_year_action"),
    path("approvals/<int:pk>/<int:year>/<str:level>/", approvals.approval_batch, name="approval_batch"),
    path("approvals/<int:pk>/<int:year>/<str:level>/action/", approvals.approval_action, name="approval_action"),
    path("schools/new/", members.school_edit, name="school_add"),
    path("schools/<int:pk>/", members.school_edit, name="school_edit"),

    path("events/", events.event_list, name="events"),
    path("events/new/", events.event_edit, name="event_add"),
    path("events/report/", events.events_report, name="events_report"),
    path("events/kinds/", events.event_types, name="event_types"),
    path("events/kinds/new/", events.event_type_edit, name="event_type_add"),
    path("events/kinds/<int:pk>/", events.event_type_edit, name="event_type_edit"),
    path("events/<uuid:pk>/", events.event_edit, name="event_edit"),
    path("events/<uuid:pk>/delete/", events.event_delete, name="event_delete"),
    path("events/<uuid:pk>/review/", events.event_review, name="event_review"),
    path("events/<uuid:pk>/registrations/", events.registrations, name="registrations"),
    path("events/<uuid:pk>/payouts/", events.event_payouts, name="event_payouts"),
    path("events/<uuid:pk>/registrations/bulk/", events.registrations_bulk, name="registrations_bulk"),
    path("events/<uuid:pk>/registrations/new/", events.registration_edit, name="registration_add"),
    path("events/<uuid:pk>/registrations/<uuid:rid>/", events.registration_edit, name="registration_edit"),

    path("applications/", applications.applications, name="applications"),
    path("applications/cv/<int:pk>/", applications.application_cv, name="application_cv"),
    path("work/", work.work, name="work"),
    path("work/jobs/<int:pk>/", work.work_job, name="work_job"),
    path("work/jobs/<int:job_pk>/interviews/new/", work.work_session_form, name="work_session_add"),
    path("work/jobs/<int:job_pk>/tests/new/", work.work_test_form, name="work_test_add"),
    path("work/sessions/<int:pk>/", work.work_session, name="work_session"),
    path("work/sessions/<int:pk>/edit/", work.work_session_form, name="work_session_edit"),
    path("work/sessions/<int:pk>/cancel/", work.work_session_cancel, name="work_session_cancel"),
    path("work/sessions/<int:pk>/delete/", work.work_session_delete, name="work_session_delete"),
    path("work/tests/<int:pk>/", work.work_test, name="work_test"),
    path("work/tests/<int:pk>/edit/", work.work_test_form, name="work_test_edit"),
    path("work/tests/<int:pk>/delete/", work.work_test_delete, name="work_test_delete"),
    path("work/answers/<int:pk>/", work.work_marking, name="work_marking"),
    path("messages/", inbox.inbox, name="inbox"),
    path("messages/<int:pk>/", inbox.inbox_action, name="inbox_action"),
    path("posts/", posts.posts, name="posts"),
    path("posts/<uuid:pk>/", posts.post_view, name="post_view"),
    path("posts/<uuid:pk>/<str:action>/", posts.post_action, name="post_action"),
    path("posts/files/<uuid:pk>/", posts.post_file, name="post_file"),
    path("content/", content.content_list, name="content_home"),
    path("content/<str:kind>/", content.content_list, name="content"),
    path("content/<str:kind>/new/", content.content_edit, name="content_add"),
    path("content/<str:kind>/<int:pk>/", content.content_edit, name="content_edit"),
    path("content/<str:kind>/<int:pk>/delete/", content.content_delete, name="content_delete"),

    path("interests/", interests.interests, name="interests"),
    path("interests/new/", interests.interest_edit, name="interest_add"),
    path("interests/<int:pk>/", interests.interest_edit, name="interest_edit"),
    path("giving/", content.giving, name="giving"),
    path("giving/campaigns/new/", content.campaign_edit, name="campaign_add"),
    path("giving/campaigns/<int:pk>/", content.campaign_edit, name="campaign_edit"),
    path("giving/record/", content.donation_record, name="donation_record"),
    path("giving/pledges/", content.pledges, name="pledges"),
    path("giving/pledges/<uuid:pk>/receive/", content.pledge_receive, name="pledge_receive"),
    path("giving/pledges/<uuid:pk>/cancel/", content.pledge_cancel, name="pledge_cancel"),
    path("giving/pledges/<uuid:pk>/proof/", content.pledge_proof, name="pledge_proof"),

    path("app/", platform.app_control, name="app_control"),
    path("site/", platform.site_settings, name="site_settings"),
    path("giving/bank-accounts/", platform.bank_accounts, name="bank_accounts"),
    path("giving/payment-keys/", platform.payment_keys, name="payment_keys"),
    path("giving/bank-accounts/new/", platform.bank_account_edit, name="bank_account_add"),
    path("giving/bank-accounts/<int:pk>/", platform.bank_account_edit, name="bank_account_edit"),
    path("giving/bank-accounts/<int:pk>/delete/", platform.bank_account_delete, name="bank_account_delete"),
    path("staff/", platform.staff_users, name="staff"),
    path("staff/new/", platform.staff_user_edit, name="staff_add"),
    path("staff/<int:pk>/", platform.staff_user_edit, name="staff_edit"),
    path("staff/<int:pk>/action/", platform.staff_user_action, name="staff_action"),
    path("staff/groups/new/", platform.staff_group_edit, name="group_add"),
    path("staff/groups/<int:pk>/", platform.staff_group_edit, name="group_edit"),
    path("security/", platform.security, name="security"),
    path("backups/", platform.backups, name="backups"),
    path("backups/state/", platform.backups_state, name="backups_state"),
    path("backups/<uuid:pk>/download/", platform.backup_download, name="backup_download"),
    path("backups/<uuid:pk>/delete/", platform.backup_delete, name="backup_delete"),
    path("audit/", platform.audit_log, name="audit"),
]
