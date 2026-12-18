from django.urls import path

from . import views

urlpatterns = [
    path("", views.FavoriteCityListCreateView.as_view(), name="favorite-list"),
]
