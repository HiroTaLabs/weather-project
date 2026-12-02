from django.urls import path

from . import views

urlpatterns = [
    path("current/", views.CurrentWeatherView.as_view(), name="current-weather"),
]
