from django.urls import path

from . import views

urlpatterns = [
    path("current/", views.CurrentWeatherView.as_view(), name="current-weather"),
    path("forecast/", views.ForecastWeatherView.as_view(), name="forecast-weather"),
]
