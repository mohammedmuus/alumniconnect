from django.urls import path

from . import views

app_name = "assessments"

urlpatterns = [
    path("", views.my_tests, name="mine"),
    path("<int:pk>/", views.take, name="take"),
    path("<int:pk>/start/", views.start, name="start"),
    path("<int:pk>/save/", views.save, name="save"),
]
