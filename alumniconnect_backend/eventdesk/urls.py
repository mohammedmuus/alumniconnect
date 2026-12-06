from django.urls import path

from . import views

app_name = "eventdesk"

urlpatterns = [
    path("", views.home, name="home"),
    path("report.<str:kind>", views.summary_export, name="summary_export"),
    path("<slug:slug>/", views.event, name="event"),
    path("<slug:slug>/people.<str:kind>", views.people_export, name="people_export"),
    path("<slug:slug>/payments.<str:kind>", views.payments_export, name="payments_export"),
]
