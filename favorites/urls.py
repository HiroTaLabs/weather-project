from django.urls import path

from . import views

urlpatterns = [
    path(
        "",
        views.FavoriteCityListCreateView.as_view(),
        name="favorite-city-list"
    ),
    path(
        "<int:pk>/",
        views.FavoriteCityDetailView.as_view(),
        name="favorite-city-detail"
    ),
    path(
        "alerts/",
        views.WeatherAlertListView.as_view(),
        name="favorite-alert-list"
    ),
    path(
        "alerts/<int:pk>/read/",
        views.WeatherAlertMarkReadView.as_view(),
        name="favorite-alert-read"
    ),
    path(
        "alerts/read-all/",
        views.WeatherAlertMarkAllReadView.as_view(),
        name="favorite-alert-read-all"
    ),
]
