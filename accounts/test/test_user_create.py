from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.core.cache import cache
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APIClient

User = get_user_model()


class UserModelTest(TestCase):
    """Test custom user creation, manager rules, and model configuration."""

    def test_create_user(self):
        """A regular user has the expected fields, password, and status flags."""
        user = User.objects.create_user(
            username="testUser",
            email="testemail@example.com",
            password="TestPassword123",
        )

        self.assertEqual(user.email, "testemail@example.com")
        self.assertEqual(user.username, "testUser")

        self.assertNotEqual(user.password, "TestPassword123")
        self.assertTrue(user.check_password("TestPassword123"))

        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_verified)

        self.assertEqual(str(user), "testUser")

    def test_create_user_requires_email_and_username(self):
        """User creation fails when either required identifier is missing."""
        with self.assertRaises(ValueError):
            User.objects.create_user(
                username="testUser", email="", password="TestPassword123"
            )

        with self.assertRaises(ValueError):
            User.objects.create_user(
                username="", email="testemail@example.com", password="TestPassword123"
            )

    def test_create_superuser(self):
        """A superuser is created with the required administrative flags."""
        admin_user = User.objects.create_superuser(
            username="testAdmin",
            email="testemail@example.com",
            password="TestPassword123",
        )

        self.assertTrue(admin_user.is_active)
        self.assertTrue(admin_user.is_staff)
        self.assertTrue(admin_user.is_superuser)
        self.assertTrue(admin_user.is_verified)

    def test_create_superuser_invalid_flags(self):
        """Superuser creation rejects an account without staff privileges."""
        with self.assertRaises(ValueError):
            admin_user = User.objects.create_superuser(
                username="testBadAdmin",
                email="testemail@example.com",
                password="TestPassword123",
                is_staff=False,
            )

    def test_username_and_email_uniqueness(self):
        """The database prevents duplicate email addresses."""
        User.objects.create_user(
            username="user1", email="same@example.com", password="TestPassword123"
        )

        with self.assertRaises(IntegrityError):
            User.objects.create_superuser(
                username="user2", email="same@example.com", password="TestPassword123"
            )

    def test_username_field_configuration(self):
        """Email is the login identifier and username is a required field."""
        self.assertEqual(User.USERNAME_FIELD, "email")
        self.assertEqual(User.REQUIRED_FIELDS, ["username"])


class SignUpTest(TestCase):
    """Test the public account registration endpoint and its safeguards."""

    def setUp(self):
        """Create an API client, resolve the signup URL, and clear the cache."""
        self.client = APIClient()
        self.url = reverse("sign-up")
        cache.clear()

    def tearDown(self):
        """Clear throttle cache entries created during the test."""
        cache.clear()

    def _valid_payload(self, **overrides):
        """Return valid signup data with optional field overrides.

        Args:
            **overrides: Signup fields to replace for a specific test case.

        Returns:
            A dictionary containing the registration request payload.
        """
        data = {
            "username": "newuser",
            "email": "testemail@example.com",
            "password": "StrongPassword123!",
            "password1": "StrongPassword123!",
        }

        data.update(overrides)
        return data

    def test_valid_signup_creates_active_unverified_user_and_returns_201(self):
        """Valid registration creates an active, unverified user with HTTP 201."""
        response = self.client.post(self.url, self._valid_payload(), format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        user = User.objects.get(email="testemail@example.com")

        self.assertEqual(user.username, "newuser")
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_verified)

    def test_response_contains_tokens_and_never_exposes_password(self):
        """Signup returns JWTs while keeping submitted passwords private."""
        payload = self._valid_payload(
            username="newuser",
            email="testemail@example.com",
            password="StrongPassword123!",
            password1="StrongPassword123!",
        )
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.assertIn("message", response.data)
        self.assertIn("our dear user", response.data)
        self.assertIn("tokens", response.data)
        self.assertIn("refresh", response.data["tokens"])
        self.assertIn("access", response.data["tokens"])
        self.assertNotIn("password", response.data)
        self.assertNotIn("password1", response.data)
        self.assertNotIn("StrongPassword123!", str(response.data))

    def test_missing_invalid_or_duplicate_email_and_username_rejected(self):
        """Invalid addresses and duplicate email or username are rejected."""
        User.objects.create_user(
            username="existinguser",
            email="existing@example.com",
            password="StrongPassword123!",
        )

        invalid_cases = [
            {"email": ""},
            {"email": "not-an-email"},
            {"email": "existing@example.com", "username": "anotheruser"},
            {"username": "existinguser", "email": "another@example.com"},
        ]

        for overrides in invalid_cases:
            response = self.client.post(
                self.url, self._valid_payload(**overrides), format="json"
            )
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.assertEqual(User.objects.count(), 1)

    def test_missing_credentials_or_mismatched_passwords_rejected(self):
        """Missing required values and mismatched passwords return HTTP 400."""
        invalid_cases = [
            {"username": ""},
            {"password": ""},
            {"password1": ""},
            {"password": "StrongPassword123!", "password1": "DifferentPassword123!"},
        ]

        for overrides in invalid_cases:
            response = self.client.post(
                self.url, self._valid_payload(**overrides), format="json"
            )
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @override_settings(
        AUTH_PASSWORD_VALIDATORS=[
            {
                "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
                "OPTIONS": {"min_length": 8},
            },
            {
                "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
            },
        ]
    )
    def test_password_policy_failures_return_validation_errors(self):
        """Passwords rejected by Django validators produce field errors."""
        weak_cases = [
            {"password": "12345678", "password1": "12345678"},
            {"password": "Ab1!", "password1": "Ab1!"},
        ]

        for overrides in weak_cases:
            response = self.client.post(
                self.url, self._valid_payload(**overrides), format="json"
            )
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn("password", response.data)
            
    def test_signup_throttle_allows_limit_and_rejects_excess_with_429(self):
        """Signup requests are allowed up to the configured per-IP limit."""
        for i in range(5):
            payload = self._valid_payload(
                username=f"throttleuser{i}",
                email=f"throttle{i}@example.com",
            )
            response = self.client.post(self.url, payload, format="json")
            self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        sixth_payload = self._valid_payload(
            username="throttleuser5",
            email="throttle5@example.com",
        )
        sixth_response = self.client.post(self.url, sixth_payload, format="json")
        self.assertEqual(sixth_response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)