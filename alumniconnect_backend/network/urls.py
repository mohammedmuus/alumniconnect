from django.urls import path

from . import views

app_name = "network"

urlpatterns = [
    path("", views.directory, name="directory"),
    path("blocked/", views.blocked_list, name="blocked"),
    path("<uuid:public_id>/block/", views.block_member, name="block"),
    path("<uuid:public_id>/unblock/", views.unblock_member, name="unblock"),
    path("<uuid:public_id>/report/", views.report_member, name="report"),
    path("<uuid:public_id>/<str:action>/", views.act, name="act"),
]
