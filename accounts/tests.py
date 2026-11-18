from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from .models import Profile

from locations.models import City

User = get_user_model()

class UserModelTest(TestCase):
    """Test custom user creation, manager rules, and model configuration."""

    def test_create_user(self):
        """A regular user has the expected fields, password, and status flags."""
        user = User.objects.create_user(
            username="testUser",
            email="testemail@example.com",
            password="TestPassword123"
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
                username="testUser",
                email="",
                password="TestPassword123"
            )
            
        with self.assertRaises(ValueError):
            User.objects.create_user(
                username="",
                email="testemail@example.com",
                password="TestPassword123"
            )
    
    def test_create_superuser(self):
        """A superuser is created with the required administrative flags."""
        admin_user = User.objects.create_superuser(
            username="testAdmin",
            email="testemail@example.com",
            password="TestPassword123"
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
                is_staff = False
            )
    
    def test_username_and_email_uniqueness(self):
        """The database prevents duplicate email addresses."""
        User.objects.create_user(
            username="user1",
            email="same@example.com",
            password="TestPassword123"
        )
        
        with self.assertRaises(IntegrityError):
            User.objects.create_superuser(
                username="user2",
                email="same@example.com",
                password="TestPassword123"
            )
            
    def test_username_field_configuration(self):
        """Email is the login identifier and username is a required field."""
        self.assertEqual(User.USERNAME_FIELD, "email")
        self.assertEqual(User.REQUIRED_FIELDS, ["username"])
        

class PROFILEMODEL(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
                username="testUser",
                email="testemail@example.com",
                password="TestPassword123"
            )
        
        self.profile = Profile.objects.get(user=self.user)
        
    def test_user_has_at_most_one_profile(self):
        self.assertTrue(Profile.objects.filter(user=self.user).exists())
        
        with self.assertRaises(IntegrityError):
            Profile.objects.create(user=self.user)
            
    def test_profile_defaults(self):
        self.assertEqual(self.profile.preferred_units, Profile.TemperatureUnit.CELSIUS)
        self.assertFalse(self.profile.email_weather_updates)
        
    def test_only_supported_temperature_units_accepted(self):
        self.profile.preferred_units = "I"
        
        with self.assertRaises(ValidationError):
            self.profile.full_clean()
            
    def test_city_optional_and_deleting_city_clears_profile_city(self):
        city=City.objects.create(
            geoname_id=112931,
            name="Tehran",
            country="IR",
            lat=35.69439,
            lon=51.42151
            )
    
        self.profile.city = city
        
        self.assertEqual(self.profile.city, city)
        
        city.delete()
        self.profile.refresh_from_db()
        self.assertIsNone(self.profile.city)
    
    def test_profile_timestamps_populated_and_updated(self):
        
        self.assertIsNotNone(self.profile.created_at)
        self.assertIsNotNone(self.profile.updated_at)
        
        initial_updated_at = self.profile.updated_at
        
        self.profile.email_weather_updates = True
        self.profile.save()
        
        self.profile.refresh_from_db()
        self.assertGreaterEqual(self.profile.updated_at, initial_updated_at)
        
    
    def test_deleting_user_deletes_profile(self):
        profile_id = self.profile.id
        
        self.user.delete()
        
        self.assertFalse(Profile.objects.filter(id=profile_id).exists())
        
# PROFILE MODEL
# [ ] A user can have at most one profile.
# [ ] Profile defaults to Celsius and weather email notifications disabled.
# [ ] Only supported temperature units are accepted.
# [ ] City is optional; deleting a city clears the profile's city.
# [ ] Deleting a user deletes that user's profile.
# [ ] Profile creation/update timestamps are populated and updated as expected.

# SIGN-UP: POST /api/accounts/sign-up/
# [ ] Valid payload creates an active, unverified user and returns HTTP 201.
# [ ] Response includes access and refresh tokens and never returns passwords.
# [ ] Missing/invalid email, duplicate email, or duplicate username is rejected.
# [ ] Missing username/password or mismatched password confirmation is rejected.
# [ ] Password-policy failures are returned as validation errors.
# [ ] Sign-up throttle allows requests below the limit and rejects excess with 429.

# LOGIN AND JWT: POST /api/accounts/token/, token/refresh/, token/verify/
# [ ] Valid email/password returns a usable access/refresh token pair.
# [ ] Wrong password, unknown email, and inactive user cannot log in.
# [ ] Login IP and IP+identifier throttles reject requests after their limits.
# [ ] Refresh endpoint issues a valid access token for a valid refresh token.
# [ ] Invalid, expired, or blacklisted refresh token cannot be refreshed.
# [ ] Verify endpoint accepts a valid token and rejects invalid/expired tokens.

# LOGOUT: POST /api/accounts/logout/
# [ ] Authenticated request with a valid refresh token blacklists it.
# [ ] Blacklisted refresh token cannot be used to refresh access credentials.
# [ ] Missing/invalid refresh token is rejected.
# [ ] Anonymous request is rejected.

# CHANGE PASSWORD: POST /api/accounts/change-password/
# [ ] Requires authentication.
# [ ] Valid current password and matching, policy-compliant new passwords succeed.
# [ ] Incorrect current password, mismatch, missing fields, and weak password fail.
# [ ] New password works for subsequent login; old password no longer works.
# [ ] IP and per-user throttles return 429 after their limits.

# REQUEST PASSWORD RESET: POST /api/accounts/reset-password/
# [ ] Valid email format returns the same generic response for existing and
#     unknown accounts (avoid account enumeration).
# [ ] Reset email is sent only to an existing account; capture it with Django's
#     in-memory email backend and inspect the generated confirmation URL/token.
# [ ] Invalid/missing email is rejected without sending email.
# [ ] IP-wide and IP+email throttles are independently enforced.

# CONFIRM PASSWORD RESET: POST /api/accounts/reset-password/confirm/<token>/
# [ ] Valid token, matching passwords, and policy-compliant password succeed.
# [ ] New password works for login and token's password fingerprint prevents reuse.
# [ ] Invalid signature, expired token, wrong token type, missing claims, and
#     deleted/nonexistent user are rejected without changing any password.
# [ ] Mismatched, missing, or policy-invalid passwords are rejected.
# [ ] IP throttle rejects excessive attempts.

# SEND/RESEND ACTIVATION: POST /api/accounts/send-activation/ and
# POST /api/accounts/resend-activation/
# [ ] Both routes require authentication and send only to the current user's email.
# [ ] Unverified user receives an activation email with a usable confirmation URL.
# [ ] Already-verified user is rejected and no email is sent.
# [ ] Per-user and per-IP limits are both enforced, including authenticated calls.

# CONFIRM ACTIVATION: GET /api/accounts/send-activation/confirm/<token>/
# [ ] Valid token sets is_verified=True without changing is_active.
# [ ] Repeating a valid confirmation is handled safely and does not alter other data.
# [ ] Invalid, expired, wrong-type, malformed, or deleted-user token is rejected.
# [ ] Endpoint is public and its IP throttle rejects excessive attempts.

# ADMIN AND URL INTEGRATION
# [ ] CustomUser, Profile, and City admin pages load for staff users.
# [ ] Non-staff users cannot access the admin site.
# [ ] Account URL names resolve to the intended views; unknown paths return 404.

# THROTTLE/IP CONFIGURATION
# [ ] Without trusted proxies, forged forwarding headers do not change the IP key.
# [ ] With configured trusted proxies, a valid proxy chain resolves the client IP.
# [ ] Untrusted or malformed proxy chains fall back to the immediate peer IP.
# [ ] Throttle tests use an isolated cache and do not depend on wall-clock waits.
