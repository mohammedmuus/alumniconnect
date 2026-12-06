from django.urls import path

from . import views

app_name = "hiring"

urlpatterns = [
    path("", views.home, name="home"),
    path("jobs/<int:pk>/", views.board, name="board"),
    path("jobs/<int:pk>/act/", views.act, name="act"),
    path("jobs/<int:pk>/export.<str:kind>", views.export, name="export"),
    path("jobs/<int:pk>/interviews/new/", views.session_form, name="session_new"),
    path("jobs/<int:pk>/interviews/<int:session_pk>/edit/", views.session_form, name="session_edit"),
    path("jobs/<int:pk>/tests/new/", views.test_form, name="test_new"),
    path("jobs/<int:pk>/tests/<int:test_pk>/edit/", views.test_form, name="test_edit"),
    path("interviews/<int:pk>/", views.session_view, name="session"),
    path("interviews/<int:pk>/cancel/", views.session_cancel, name="session_cancel"),
    path("interviews/<int:pk>/delete/", views.session_delete, name="session_delete"),
    path("tests/<int:pk>/", views.test_view, name="test"),
    path("tests/<int:pk>/delete/", views.test_delete, name="test_delete"),
    path("answers/<int:pk>/", views.test_marking, name="marking"),
]
