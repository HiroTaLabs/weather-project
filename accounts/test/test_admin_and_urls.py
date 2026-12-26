from django.contrib import admin
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import resolve, reverse

from rest_framework import status
from rest_framework_simplejwt.views import TokenRefreshView, TokenVerifyView

from accounts import urls as accounts_urls
from accounts import views
from accounts.models import Profile
from locations.models import City
from favorites.models import FavoriteCity

User = get_user_model()


def admin_url(model, action, *args):
    """Build an admin URL for a model, such as its changelist or add page.

    Args:
        model: The model class.
        action: One of ``"changelist"``, ``"add"``, or ``"change"``.
        *args: Positional URL arguments, such as the object's primary key.

    Returns:
        The URL path.
    """
    meta = model._meta
    return reverse(f"admin:{meta.app_label}_{meta.model_name}_{action}", args=args)


class AdminPagesTest(TestCase):
    """Test admin registration, page loading, search, and access control."""

    def setUp(self):
        """Create staff, non-staff, and sample data for every admin model."""
        self.password = "StrongPassword123!"
        self.superuser = User.objects.create_superuser(
            email="admin@example.com",
            username="adminuser",
            password=self.password,
        )
        self.regular_user = User.objects.create_user(
            email="regular@example.com",
            username="regularuser",
            password=self.password,
        )
        self.city = City.objects.create(
            geoname_id=112931,
            name="Tehran",
            country="IR",
            lat=35.69439,
            lon=51.42151,
        )
        # The profile is created by the post_save signal on user creation.
        self.profile = Profile.objects.get(user=self.regular_user)
        self.profile.city = self.city
        self.profile.save()

        # Model -> an existing object, used for change pages.
        self.targets = {
            User: self.regular_user,
            Profile: self.profile,
            City: self.city,
            FavoriteCity: FavoriteCity.objects.create(
                user=self.regular_user,
                city=self.city,
            ),
        }

    def test_models_are_registered_in_admin(self):
        """CustomUser, Profile, City, and FavoriteCity are registered."""
        for model in self.targets:
            with self.subTest(model=model.__name__):
                self.assertTrue(admin.site.is_registered(model))

    def test_staff_can_load_changelist_add_and_change_pages(self):
        """A superuser gets HTTP 200 on the list, add, and change page of each model."""
        self.client.force_login(self.superuser)

        for model, obj in self.targets.items():
            pages = {
                "changelist": admin_url(model, "changelist"),
                "add": admin_url(model, "add"),
                "change": admin_url(model, "change", obj.pk),
            }
            for page_name, url in pages.items():
                with self.subTest(model=model.__name__, page=page_name):
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_changelist_search_returns_matching_rows(self):
        """Search fields are valid lookups and return the expected result count.

        ``ProfileAdmin`` searches through relations (``user__email`` and
        ``city__name``). Those lookups are only evaluated when a search is
        run, so a typo in them would not show up in a plain page-load test.
        """
        self.client.force_login(self.superuser)

        cases = {
            "user_by_username": (User, "regularuser", 1),
            "user_no_match": (User, "no-such-user", 0),
            "profile_by_user_email": (Profile, "regular@example.com", 1),
            "profile_by_city_name": (Profile, "Tehran", 1),
            "profile_no_match": (Profile, "no-such-city", 0),
        }

        for name, (model, term, expected_count) in cases.items():
            with self.subTest(case=name):
                response = self.client.get(admin_url(model, "changelist"), {"q": term})
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(response.context["cl"].result_count, expected_count)

        # City search fields are defined in the locations app; only check that
        # a search does not crash.
        response = self.client.get(admin_url(City, "changelist"), {"q": "Tehran"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_profile_city_autocomplete_finds_cities(self):
        """The city autocomplete used by ``ProfileAdmin`` returns matching cities.

        ``autocomplete_fields`` on ``ProfileAdmin`` only works when the City
        admin defines ``search_fields``, so this connects the two apps.
        """
        self.client.force_login(self.superuser)

        response = self.client.get(
            reverse("admin:autocomplete"),
            {
                "term": "Tehran",
                "app_label": "accounts",
                "model_name": "profile",
                "field_name": "city",
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.json()["results"]
        self.assertEqual([item["id"] for item in results], [str(self.city.pk)])

    def test_non_staff_users_cannot_access_the_admin(self):
        """Anonymous, regular, and inactive-staff users are sent to the login page."""
        inactive_staff = User.objects.create_user(
            email="inactivestaff@example.com",
            username="inactivestaff",
            password=self.password,
            is_staff=True,
            is_active=False,
        )

        urls = {"index": reverse("admin:index")}
        for model in self.targets:
            urls[f"{model.__name__}_changelist"] = admin_url(model, "changelist")

        visitors = {
            "anonymous": None,
            "regular_user": self.regular_user,
            "inactive_staff": inactive_staff,
        }

        for visitor_name, visitor in visitors.items():
            self.client.logout()
            if visitor is not None:
                self.client.force_login(visitor)

            for url_name, url in urls.items():
                with self.subTest(visitor=visitor_name, page=url_name):
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, status.HTTP_302_FOUND)
                    self.assertTrue(response.url.startswith(reverse("admin:login")))

    def test_staff_without_model_permissions_gets_403(self):
        """A staff user may open the admin index but not models they cannot view."""
        plain_staff = User.objects.create_user(
            email="plainstaff@example.com",
            username="plainstaff",
            password=self.password,
            is_staff=True,
        )
        self.client.force_login(plain_staff)

        index_response = self.client.get(reverse("admin:index"))
        self.assertEqual(index_response.status_code, status.HTTP_200_OK)

        for model in self.targets:
            with self.subTest(model=model.__name__):
                response = self.client.get(admin_url(model, "changelist"))
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class AccountUrlsTest(TestCase):
    """Test that account URL names map to the intended paths and views."""

    TOKEN = "sample-token"

    # URL name -> (kwargs, path after the accounts prefix, expected view class)
    EXPECTED_ROUTES = {
        "sign-up": ({}, "sign-up/", views.SignUpApiView),
        "logout": ({}, "logout/", views.LogoutApiView),
        "change-password": ({}, "change-password/", views.ChangePasswordApiView),
        "reset-password": ({}, "reset-password/", views.ResetPasswordApiView),
        "reset-password-confirm": (
            {"token": TOKEN},
            f"reset-password/confirm/{TOKEN}/",
            views.ResetPasswordConfirmApiView,
        ),
        "activation": ({}, "send-activation/", views.SendActivationApiView),
        "activation-confirm": (
            {"token": TOKEN},
            f"send-activation/confirm/{TOKEN}/",
            views.ConfirmApiViewActivation,
        ),
        "resend-activation": ({}, "resend-activation/", views.SendActivationApiView),
        "token_obtain_pair": ({}, "token/", views.LoginApiView),
        "token_refresh": ({}, "token/refresh/", TokenRefreshView),
        "token_verify": ({}, "token/verify/", TokenVerifyView),
        "profile": (
            {},
            "profile/",
            views.ProfileRetrieveUpdateView,
        ),
    }

    def setUp(self):
        """Work out the prefix the accounts URLs are mounted under."""
        self.prefix = reverse("sign-up")[: -len("sign-up/")]

    def test_accounts_urls_are_mounted_under_api_accounts(self):
        """The accounts URLs live under ``/api/accounts/``.

        This is the only place the mount point is hard-coded. Change it here
        if the project's root URL configuration changes.
        """
        self.assertEqual(self.prefix, "/api/accounts/")

    def test_url_names_reverse_to_the_expected_paths(self):
        """Each URL name reverses to its documented public path."""
        for name, (kwargs, suffix, _view) in self.EXPECTED_ROUTES.items():
            with self.subTest(name=name):
                self.assertEqual(reverse(name, kwargs=kwargs), self.prefix + suffix)

    def test_url_names_resolve_to_the_intended_views(self):
        """Each path resolves back to its URL name, view class, and URL kwargs."""
        for name, (kwargs, suffix, view_class) in self.EXPECTED_ROUTES.items():
            with self.subTest(name=name):
                match = resolve(self.prefix + suffix)
                self.assertEqual(match.url_name, name)
                self.assertIs(match.func.view_class, view_class)
                self.assertEqual(match.kwargs, kwargs)

    def test_every_declared_url_is_covered_by_these_tests(self):
        """A route added to ``accounts/urls.py`` must also be added to the tests."""
        declared_names = {pattern.name for pattern in accounts_urls.urlpatterns}
        self.assertEqual(declared_names, set(self.EXPECTED_ROUTES))

    def test_unknown_paths_return_404(self):
        """Unknown, misspelled, legacy, and mis-mounted paths return 404."""
        paths = {
            "unknown_route": self.prefix + "does-not-exist/",
            "accounts_root": self.prefix,
            "old_misspelled_sign_up": self.prefix + "sing-up/",
            "old_double_api_prefix": self.prefix + "api/token/verify/",
            "confirm_without_token": self.prefix + "send-activation/confirm/",
            "reset_confirm_without_token": self.prefix + "reset-password/confirm/",
            "extra_segment_after_route": self.prefix + "token/refresh/extra/",
            "token_route_outside_prefix": "/token/",
        }

        for name, path in paths.items():
            with self.subTest(case=name):
                response = self.client.get(path)
                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
