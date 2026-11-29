from django.urls import path

from . import views

urlpatterns = [
    # Authentication endpoints
    path("cities/", views.CityListView.as_view(), name="Cities"),
]
