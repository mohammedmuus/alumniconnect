from django.urls import path

from . import views_approvals as approvals_api
from . import views_auth as auth
from . import views_events as ev
from . import views_feed as feed
from . import views_files as files
from . import views_giving as giving
from . import views_jobs as jobs
from . import views_messages as chat
from . import views_groups as grp
from . import views_people as people
from . import views_saved as saved_api
from . import views_tastes as tastes_api
from . import views_work as work

app_name = "api"

V1 = "v1/"

urlpatterns = [
    # opening the app, signing in and joining
    path(V1 + "config/", auth.config, name="config"),
    path(V1 + "choices/", auth.choices, name="choices"),
    path(V1 + "auth/signin/", auth.signin, name="signin"),
    path(V1 + "auth/google/", auth.google_signin, name="google_signin"),
    path(V1 + "auth/code/send/", auth.code_send, name="code_send"),
    path(V1 + "auth/code/verify/", auth.code_verify, name="code_verify"),
    path(V1 + "auth/refresh/", auth.refresh, name="refresh"),
    path(V1 + "auth/signout/", auth.signout, name="signout"),
    path(V1 + "auth/signout/everywhere/", auth.signout_everywhere, name="signout_everywhere"),
    path(V1 + "auth/join/", auth.join, name="join"),
    path(V1 + "auth/join/verify/", auth.join_verify, name="join_verify"),
    path(V1 + "auth/join/resend/", auth.join_resend, name="join_resend"),
    path(V1 + "auth/forgot/", auth.forgot, name="forgot"),
    path(V1 + "auth/reset/", auth.reset, name="reset"),

    # me, members and connections
    path(V1 + "home/", people.home, name="home"),
    path(V1 + "search/", people.search, name="search"),
    path(V1 + "me/", people.me, name="me"),
    path(V1 + "me/tour/", people.tour_done, name="tour_done"),
    path(V1 + "push/", people.push_device, name="push_device"),
    path(V1 + "me/privacy/", people.privacy, name="privacy"),
    path(V1 + "me/cv/", people.my_cv, name="my_cv"),
    path(V1 + "me/approval/ask/", approvals_api.approval_ask, name="approval_ask"),
    path(V1 + "approvals/", approvals_api.approvals, name="approvals"),
    path(V1 + "approvals/<uuid:public_id>/approve/", approvals_api.approval_give, name="approval_give"),
    path(V1 + "me/card.png", people.id_card, name="id_card"),
    path(V1 + "me/password/", people.password, name="password"),
    path(V1 + "me/close/", people.close_account, name="close_account"),
    path(V1 + "members/", people.directory, name="directory"),
    path(V1 + "members/invitations/", people.invitations, name="invitations"),
    path(V1 + "members/suggested/", people.suggested_people, name="suggested"),
    path(V1 + "members/filters/", people.directory_filters, name="directory_filters"),
    path(V1 + "members/find/", people.people, name="people"),
    path(V1 + "members/<uuid:public_id>/", people.member, name="member"),
    path(V1 + "members/<uuid:public_id>/block/", people.member_block, name="member_block"),
    path(V1 + "members/<uuid:public_id>/report/", people.member_report, name="member_report"),
    path(V1 + "me/blocked/", people.blocked_members, name="blocked_members"),
    path(V1 + "report-reasons/", people.report_reasons, name="report_reasons"),
    path(V1 + "members/<uuid:public_id>/posts/", feed.member_posts, name="member_posts"),
    path(V1 + "members/<uuid:public_id>/photos/", feed.member_photos, name="member_photos"),
    path(V1 + "saved/", saved_api.saved, name="saved"),
    path(V1 + "saved/folders/", saved_api.folders, name="save_folders"),
    path(V1 + "saved/folders/<int:pk>/", saved_api.folder, name="save_folder"),
    path(V1 + "saved/move/", saved_api.saved_move, name="saved_move"),
    path(V1 + "members/<uuid:public_id>/<str:action>/", people.connection, name="connection"),

    # feed and comments
    path(V1 + "feed/", feed.feed, name="feed"),
    path(V1 + "reels/", feed.reels, name="reels"),
    path(V1 + "posts/", feed.post_create, name="post_create"),
    path(V1 + "posts/<uuid:pk>/", feed.post_detail, name="post"),
    path(V1 + "posts/<uuid:pk>/publish/", feed.post_publish, name="post_publish"),
    path(V1 + "posts/<uuid:pk>/audience/", feed.post_audience, name="post_audience"),
    path(V1 + "posts/<uuid:pk>/like/", feed.post_like, name="post_like"),
    path(V1 + "posts/<uuid:pk>/fewer/", feed.post_fewer, name="post_fewer"),
    path(V1 + "posts/seen/", feed.posts_seen, name="posts_seen"),
    path(V1 + "me/interests/", tastes_api.interests, name="interests"),
    path(V1 + "for-you/", tastes_api.for_you, name="for_you"),
    path(V1 + "posts/<uuid:pk>/save/", feed.post_save, name="post_save"),
    path(V1 + "posts/<uuid:pk>/report/", feed.post_report, name="post_report"),
    path(V1 + "posts/<uuid:pk>/comments/", feed.comments, name="comments"),
    path(V1 + "files/posts/<uuid:pk>/", feed.post_file, name="post_file"),
    path(V1 + "comments/<int:pk>/", feed.comment_delete, name="comment_delete"),
    path(V1 + "comments/<int:pk>/like/", feed.comment_like, name="comment_like"),
    path(V1 + "comments/<int:pk>/share/", feed.comment_share, name="comment_share"),
    path(V1 + "comments/<int:pk>/private/", feed.comment_private, name="comment_private"),

    # messages and notifications
    path(V1 + "messages/", chat.inbox, name="inbox"),
    path(V1 + "messages/<uuid:public_id>/", chat.thread, name="thread"),
    path(V1 + "messages/<uuid:public_id>/new/", chat.thread_new, name="thread_new"),
    path(V1 + "messages/<uuid:public_id>/shared/", chat.thread_shared, name="thread_shared"),
    path(V1 + "messages/<uuid:public_id>/typing/", chat.thread_typing, name="thread_typing"),
    path(V1 + "messages/<uuid:public_id>/pin/", chat.thread_pin, name="thread_pin"),
    path(V1 + "messages/<uuid:public_id>/mute/", chat.thread_mute, name="thread_mute"),
    path(V1 + "messages/<uuid:public_id>/search/", chat.thread_search, name="thread_search"),
    path(V1 + "messages/m/<int:pk>/react/", chat.message_react, name="message_react"),
    path(V1 + "messages/m/<int:pk>/delete/", chat.message_delete, name="message_delete"),
    path(V1 + "messages/m/<int:pk>/undo/", chat.message_undo, name="message_undo"),
    path(V1 + "files/messages/<int:pk>/", chat.message_file, name="message_file"),
    path(V1 + "groups/", grp.groups, name="groups"),
    path(V1 + "groups/people/", grp.group_people, name="group_people"),
    path(V1 + "groups/join/<str:code>/", grp.group_join, name="group_join"),
    path(V1 + "groups/<uuid:public_id>/photo/", grp.group_photo, name="group_photo"),
    path(V1 + "groups/<uuid:public_id>/", grp.group_thread, name="group_thread"),
    path(V1 + "groups/<uuid:public_id>/new/", grp.group_new, name="group_new"),
    path(V1 + "groups/<uuid:public_id>/typing/", grp.group_typing, name="group_typing"),
    path(V1 + "groups/<uuid:public_id>/pin/", grp.group_pin, name="group_pin"),
    path(V1 + "groups/<uuid:public_id>/mute/", grp.group_mute, name="group_mute"),
    path(V1 + "groups/<uuid:public_id>/search/", grp.group_search, name="group_search"),
    path(V1 + "groups/<uuid:public_id>/shared/", grp.group_shared, name="group_shared"),
    path(V1 + "groups/<uuid:public_id>/info/", grp.group_info, name="group_info"),
    path(V1 + "share/", grp.share, name="share"),
    path(V1 + "notifications/", chat.notifications, name="notifications"),
    path(V1 + "notifications/read/", chat.notifications_read, name="notifications_read"),
    path(V1 + "notifications/settings/", chat.notify_prefs, name="notify_prefs"),
    path(V1 + "notifications/clear/", chat.notifications_clear, name="notifications_clear"),
    path(V1 + "notifications/<int:pk>/", chat.notification_remove, name="notification_remove"),
    path(V1 + "pulse/", chat.pulse, name="pulse"),
    path(V1 + "pulse/key/", chat.pulse_key_new, name="pulse_key"),
    path(V1 + "pulse/peek/", chat.pulse_peek, name="pulse_peek"),

    # events, tickets and payments
    path(V1 + "events/", ev.events, name="events"),
    path(V1 + "events/types/", ev.event_types, name="event_types"),
    path(V1 + "events/new/", ev.event_save, name="event_new"),
    path(V1 + "events/<slug:slug>/", ev.event_detail, name="event"),
    path(V1 + "events/<slug:slug>/edit/", ev.event_save, name="event_edit"),
    path(V1 + "events/<slug:slug>/cancel/", ev.event_cancel, name="event_cancel"),
    path(V1 + "events/<slug:slug>/delete/", ev.event_delete, name="event_delete"),
    path(V1 + "events/<slug:slug>/people/", ev.event_people, name="event_people"),
    path(V1 + "events/<slug:slug>/register/", ev.register, name="event_register"),
    path(V1 + "events/<slug:slug>/unregister/", ev.unregister, name="event_unregister"),
    path(V1 + "events/<slug:slug>/reference/", ev.payment_reference, name="event_reference"),
    path(V1 + "events/<slug:slug>/pay/", ev.event_pay, name="event_pay"),
    path(V1 + "events/<slug:slug>/ticket/", ev.ticket, name="ticket"),
    path(V1 + "events/<slug:slug>/ticket.png", ev.ticket_qr, name="ticket_qr"),
    path(V1 + "payments/<uuid:pk>/", ev.payment_status, name="payment_status"),
    path(V1 + "payments/<uuid:pk>/test/", ev.payment_test, name="payment_test"),

    # jobs and hiring
    path(V1 + "jobs/", jobs.jobs, name="jobs"),
    path(V1 + "jobs/new/", jobs.job_save_form, name="job_new"),
    path(V1 + "jobs/<int:pk>/", jobs.job_detail, name="job"),
    path(V1 + "jobs/<int:pk>/edit/", jobs.job_save_form, name="job_edit"),
    path(V1 + "jobs/<int:pk>/save/", jobs.job_save, name="job_save"),
    path(V1 + "jobs/<int:pk>/apply/", jobs.job_apply, name="job_apply"),
    path(V1 + "jobs/<int:pk>/toggle/", jobs.job_toggle, name="job_toggle"),
    path(V1 + "files/cv/<int:pk>/", jobs.cv_file, name="cv_file"),
    path(V1 + "hiring/", jobs.hiring, name="hiring"),
    path(V1 + "hiring/jobs/<int:pk>/", jobs.board, name="hiring_board"),
    path(V1 + "hiring/jobs/<int:pk>/interviews/", jobs.interview_save, name="interview_new"),
    path(V1 + "hiring/jobs/<int:pk>/interviews/<int:session_pk>/", jobs.interview_save, name="interview_edit"),
    path(V1 + "hiring/jobs/<int:pk>/tests/", jobs.test_save, name="test_new"),
    path(V1 + "hiring/jobs/<int:pk>/tests/<int:test_pk>/", jobs.test_save, name="test_edit"),
    path(V1 + "hiring/interviews/<int:pk>/", jobs.interview, name="interview"),
    path(V1 + "hiring/interviews/<int:pk>/cancel/", jobs.interview_cancel, name="interview_cancel"),
    path(V1 + "hiring/tests/<int:pk>/", jobs.test_detail, name="hiring_test"),
    path(V1 + "hiring/answers/<int:pk>/", jobs.marking, name="marking"),

    # invitations and tests
    path(V1 + "invites/", work.invites, name="invites"),
    path(V1 + "invites/<int:pk>/", work.invite, name="invite"),
    path(V1 + "tests/<int:pk>/", work.test, name="test"),
    path(V1 + "tests/<int:pk>/start/", work.test_start, name="test_start"),
    path(V1 + "tests/<int:pk>/answers/", work.test_answers, name="test_answers"),

    # mentoring and the mentorship workspace
    path(V1 + "mentoring/", work.mentors, name="mentors"),
    path(V1 + "mentoring/requests/", work.mentoring_requests, name="mentoring_requests"),
    path(V1 + "mentorship/mentees/add/", work.mentee_add, name="mentee_add"),
    path(V1 + "mentoring/requests/<int:pk>/withdraw/", work.mentoring_withdraw, name="mentoring_withdraw"),
    path(V1 + "mentoring/requests/<int:pk>/<str:action>/", work.mentoring_answer, name="mentoring_answer"),
    path(V1 + "mentoring/offer/", work.mentor_offer, name="mentor_offer"),
    path(V1 + "mentoring/ask/<uuid:public_id>/", work.mentor_ask, name="mentor_ask"),
    path(V1 + "settings/turn-on/<str:what>/", work.switch_on, name="switch_on"),
    path(V1 + "mentorship/", work.mentorship, name="mentorship"),
    path(V1 + "mentorship/programmes/", work.programme_save, name="programme_new"),
    path(V1 + "mentorship/programmes/<int:pk>/", work.programme, name="programme"),
    path(V1 + "mentorship/programmes/<int:pk>/edit/", work.programme_save, name="programme_edit"),
    path(V1 + "mentorship/programmes/<int:pk>/invite/", work.programme_invite, name="programme_invite"),
    path(V1 + "mentorship/programmes/<int:pk>/cancel/", work.programme_cancel, name="programme_cancel"),

    # event management
    path(V1 + "event-management/", work.eventdesk, name="eventdesk"),
    path(V1 + "event-management/<slug:slug>/", work.eventdesk_event, name="eventdesk_event"),

    # giving
    path(V1 + "giving/", giving.campaigns, name="campaigns"),
    path(V1 + "giving/mine/", giving.my_giving, name="my_giving"),
    path(V1 + "giving/<slug:slug>/", giving.campaign, name="campaign"),
    path(V1 + "giving/<slug:slug>/give/", giving.give, name="give"),
    path(V1 + "giving/<slug:slug>/pledge/", giving.pledge, name="pledge"),

    # branded files opened in the browser
    path(V1 + "downloads/", files.ticket, name="download_ticket"),
    path("dl/<uuid:pk>/", files.download, name="download"),
]
