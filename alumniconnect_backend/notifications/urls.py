from django.urls import path

from . import views

app_name = "notifications"

urlpatterns = [
    path("", views.note_list, name="list"),
    path("poll/", views.poll, name="poll"),
    path("<int:pk>/open/", views.open_note, name="open"),
    path("<int:pk>/remove/", views.remove_note, name="remove"),
    path("clear/", views.clear_notes, name="clear"),
]
