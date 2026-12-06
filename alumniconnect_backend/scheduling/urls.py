from django.urls import path

from . import views

app_name = "scheduling"

urlpatterns = [
    path("", views.my_invites, name="mine"),
    path("<int:pk>/", views.invite_view, name="invite"),
    path("<int:pk>/reply/", views.respond, name="respond"),
]
