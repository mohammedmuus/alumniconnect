from django.urls import path

from . import views
from . import views_groups as vg

app_name = "messaging"

urlpatterns = [
    path("", views.inbox, name="inbox"),
    path("list/", views.conv_list, name="list"),
    path("to/<uuid:public_id>/", views.thread, name="thread"),
    path("to/<uuid:public_id>/new/", views.new, name="new"),
    path("to/<uuid:public_id>/older/", views.older, name="older"),
    path("to/<uuid:public_id>/shared/", views.thread_shared, name="shared"),
    path("to/<uuid:public_id>/typing/", views.typing, name="typing"),
    path("to/<uuid:public_id>/pin/", views.pin_thread, name="pin"),
    path("to/<uuid:public_id>/mute/", views.mute_thread, name="mute"),
    path("to/<uuid:public_id>/search/", views.search_thread, name="search"),
    path("m/<int:pk>/react/", views.message_react, name="react"),
    path("m/<int:pk>/delete/", views.message_delete, name="delete"),
    path("m/<int:pk>/undo/", views.message_undo, name="undo"),
    path("files/<int:pk>/", views.message_file, name="file"),
    path("groups/new/", vg.group_create, name="group_create"),
    path("groups/people/", vg.group_people, name="group_people"),
    path("g/<uuid:public_id>/", vg.group, name="group"),
    path("g/<uuid:public_id>/new/", vg.group_new, name="group_new"),
    path("g/<uuid:public_id>/older/", vg.group_older, name="group_older"),
    path("g/<uuid:public_id>/typing/", vg.group_typing, name="group_typing"),
    path("g/<uuid:public_id>/pin/", vg.group_pin, name="group_pin"),
    path("g/<uuid:public_id>/mute/", vg.group_mute, name="group_mute"),
    path("g/<uuid:public_id>/info/", vg.group_info, name="group_info"),
    path("share/", vg.share, name="share"),
    path("g/<uuid:public_id>/photo/", vg.group_photo, name="group_photo"),
    path("join/<str:code>/", vg.join, name="join"),
]
