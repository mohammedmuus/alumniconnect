from django.urls import path

from . import views

app_name = "feed"

urlpatterns = [
    path("", views.more, name="more"),
    path("new/", views.create, name="create"),
    path("<uuid:pk>/", views.detail, name="detail"),
    path("<uuid:pk>/publish/", views.publish, name="publish"),
    path("<uuid:pk>/edit/", views.edit, name="edit"),
    path("<uuid:pk>/audience/", views.audience, name="audience"),
    path("<uuid:pk>/delete/", views.delete, name="delete"),
    path("<uuid:pk>/like/", views.like, name="like"),
    path("<uuid:pk>/fewer/", views.fewer, name="fewer"),
    path("seen/", views.seen, name="seen"),
    path("<uuid:pk>/save/", views.save, name="save"),
    path("<uuid:pk>/comments/", views.comments, name="comments"),
    path("<uuid:pk>/report/", views.report, name="report"),
    path("comments/<int:pk>/delete/", views.comment_delete, name="comment_delete"),
    path("comments/<int:pk>/like/", views.comment_like, name="comment_like"),
    path("comments/<int:pk>/share/", views.comment_share, name="comment_share"),
    path("comments/<int:pk>/message/", views.comment_dm, name="comment_dm"),
    path("people/", views.people, name="people"),
    path("files/<uuid:pk>/", views.media, name="media"),
]
