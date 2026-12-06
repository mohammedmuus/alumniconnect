from django.urls import path

from . import views

app_name = "mentorship"

urlpatterns = [
    path("", views.home, name="home"),
    path("mentees.<str:kind>", views.mentees_export, name="mentees_export"),
    path("mentees/add/", views.add_mentee, name="add_mentee"),
    path("programmes/new/", views.programme_form, name="programme_new"),
    path("programmes/<int:pk>/", views.programme, name="programme"),
    path("programmes/<int:pk>/edit/", views.programme_form, name="programme_edit"),
    path("programmes/<int:pk>/invite/", views.invite, name="invite"),
    path("programmes/<int:pk>/cancel/", views.cancel, name="cancel"),
    path("programmes/<int:pk>/delete/", views.delete, name="delete"),
]
