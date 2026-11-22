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
        }

    def test_models_are_registered_in_admin(self):
        """CustomUser, Profile, and City are all registered with the admin."""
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

    