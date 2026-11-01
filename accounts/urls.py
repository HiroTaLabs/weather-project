from django.urls import include, path

from . import views

urlpatterns = [
    path("sing-up/", views.SingUpApiView.as_view(), name="sing-up"),
]
