from django.urls import path

from . import views

urlpatterns = [
    path("", views.FavoriteCityListCreateView.as_view(), name="favorite-city-list"),
    path(
        "<int:pk>/",
        views.FavoriteCityDetailView.as_view(),
        name="favorite-city-detail"
    ),
]
