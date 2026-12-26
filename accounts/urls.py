from django.urls import path

from rest_framework_simplejwt.views import (
    TokenRefreshView,
    TokenVerifyView,
)

from . import views

urlpatterns = [
    # Authentication endpoints
    path("sign-up/", views.SignUpApiView.as_view(), name="sign-up"),
    path("logout/", views.LogoutApiView.as_view(), name="logout"),
    # password change endpoint
    path(
        "change-password/",
        views.ChangePasswordApiView.as_view(),
        name="change-password",
    ),
    path(
        "reset-password/", views.ResetPasswordApiView.as_view(), name="reset-password"
    ),
    path(
        "reset-password/confirm/<str:token>/",
        views.ResetPasswordConfirmApiView.as_view(),
        name="reset-password-confirm",
    ),
    # activation
    path(
        "send-activation/",
        views.SendActivationApiView.as_view(),
        name="activation",
    ),
    path(
        "send-activation/confirm/<str:token>/",
        views.ConfirmApiViewActivation.as_view(),
        name="activation-confirm",
    ),
    path(
        "resend-activation/",
        views.SendActivationApiView.as_view(),
        name="resend-activation",
    ),
    # JWT token endpoints
    path("token/", views.LoginApiView.as_view(), name="token_obtain_pair"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("token/verify/", TokenVerifyView.as_view(), name="token_verify"),
    # profile
    path("profile/", views.ProfileRetrieveUpdateView.as_view(), name="profile"),
]
