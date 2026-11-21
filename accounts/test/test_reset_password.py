import re
from datetime import timedelta

from urllib.parse import urlparse
from unittest.mock import patch
from accounts.throttles import PasswordResetIPThrottle

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from accounts.tokens import PasswordResetToken

User = get_user_model()



@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "accounts-reset-password-throttle-tests",
        }
    },
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class RequestPasswordResetTest(TestCase):
    """Test password-reset request behavior, email capture, and dual throttles."""

    def setUp(self):
        self.client = APIClient()
        self.url = reverse("reset-password")
        self.user = User.objects.create_user(
            username="resetuser",
            email="reset@example.com",
            password="OldPassword123!",
        )
        cache.clear()
        mail.outbox.clear()
        
    def tearDown(self):
        cache.clear()
        mail.outbox.clear()
    
    def test_same_generic_response_for_existing_and_unknown_accounts(self):
        existing_resp = self.client.post(
            self.url,
            {"email": self.user.email},
            format="json",
            REMOTE_ADDR="198.51.100.1",
        )
        
        unknown_resp = self.client.post(
            self.url,
            {"email": "unknown@example.com"},
            format="json",
            REMOTE_ADDR="198.51.100.2",
        )
        
        self.assertEqual(existing_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(unknown_resp.status_code, status.HTTP_200_OK)

        self.assertEqual(existing_resp.data, unknown_resp.data)
        
    def test_reset_email_sent_only_for_existing_account_with_token_url(self):
        self.client.post(
            self.url,
            {"email": "unknown@example.com"},
            format="json",
            REMOTE_ADDR="198.51.100.10",
        )
        self.assertEqual(len(mail.outbox), 0)
        
        response = self.client.post(
            self.url,
            {"email": self.user.email},
            format="json",
            REMOTE_ADDR="198.51.100.11",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        
        sent_email = mail.outbox[0]
        self.assertEqual(sent_email.to, [self.user.email])
        
        _match = re.search(r"https?://\S+", sent_email.body)
        self.assertIsNotNone(_match)
        
        confirm_url = _match.group(0)
        parsed_path = urlparse(confirm_url).path
        url_template = reverse(
            "reset-password-confirm", kwargs={"token": "placeholder"}
        )
        expected_prefix = url_template.split("placeholder", maxsplit=1)[0]
        
        self.assertTrue(parsed_path.startswith(expected_prefix))
        token = parsed_path[len(expected_prefix) :].rstrip("/")
        self.assertTrue(len(token) > 0)
        
    def test_invalid_or_missing_email_rejected_without_sending_email(self):
        invalid_payloads = [
            {},
            {"email": ""},
            {"email": "not-an-email"},
        ]

        for idx, payload in enumerate(invalid_payloads):
            response = self.client.post(
                self.url,
                payload,
                format="json",
                REMOTE_ADDR=f"198.51.100.{20 + idx}",
            )
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.assertEqual(len(mail.outbox), 0)

    def test_ip_and_ip_email_throttles_enforced_independently(self):
        limit = 5

        for i in range(limit):
            resp = self.client.post(
                self.url,
                {"email": f"ip-target-{i}@example.com"},
                format="json",
                REMOTE_ADDR="198.51.100.50",
            )
            self.assertEqual(resp.status_code, status.HTTP_200_OK)

        ip_blocked = self.client.post(
            self.url,
            {"email": "ip-another@example.com"},
            format="json",
            REMOTE_ADDR="198.51.100.50",
        )
        self.assertEqual(ip_blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)


        cache.clear()
        fixed_ip = "203.0.113.50"

        with patch.object(PasswordResetIPThrottle, "rate", "100/hour"):
            for _ in range(limit):
                resp = self.client.post(
                    self.url,
                    {"email": self.user.email},
                    format="json",
                    REMOTE_ADDR=fixed_ip,
                )
                self.assertEqual(resp.status_code, status.HTTP_200_OK)

            different_email_ok = self.client.post(
                self.url,
                {"email": "other-fresh@example.com"},
                format="json",
                REMOTE_ADDR=fixed_ip,
            )
            self.assertEqual(different_email_ok.status_code, status.HTTP_200_OK)

            ip_email_blocked = self.client.post(
                self.url,
                {"email": self.user.email},
                format="json",
                REMOTE_ADDR=fixed_ip,
            )
            self.assertEqual(
                ip_email_blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS
            )
            
@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "accounts-reset-password-confirm-throttle-tests",
        }
    }
)
class ConfirmPasswordResetTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.login_url = reverse("token_obtain_pair")
        self.initial_password = "OldPassword123!"
        self.new_password = "NewPassword789$"
        
        self.user = User.objects.create_user(
            username="resetuser",
            email="reset@example.com",
            password="OldPassword123!",
        )
        cache.clear()
        
    def tearDown(self):
        cache.clear()
        
    def _confirm_url(self, token):
        return reverse("reset-password-confirm", kwargs={"token": token})
    
    def _valid_payload(self, **overrides):
        data = {
            "new_password": self.new_password,
            "confirm_password": self.new_password,
        }
        data.update(overrides)
        return data
    
    def test_valid_token_and_matching_strong_passwords_succeed(self):
        token = str(PasswordResetToken.for_user(self.user))
        response = self.client.post(
            self._confirm_url(token),
            self._valid_payload(),
            format="json",
        )
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.new_password))
        self.assertFalse(self.user.check_password(self.initial_password))
        
    def test_new_password_works_for_login_and_token_reuse_is_prevented(self):
        token = str(PasswordResetToken.for_user(self.user))
        first_resp = self.client.post(
            self._confirm_url(token),
            self._valid_payload(),
            format="json",
        )
        self.assertEqual(first_resp.status_code, status.HTTP_200_OK)
        
        
        login_resp = self.client.post(
            self.login_url,
            {
                "email":self.user.email,
                "password":self.new_password
            },
            format="json"
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)
        
        reuse_resp = self.client.post(
            self._confirm_url(token),
            {
                "new_password": "AnotherPassword999#",
                "confirm_password": "AnotherPassword999#",
            },
            format="json"
        )
        self.assertEqual(reuse_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.new_password))
        
    def test_invalid_expired_wrong_type_missing_claims_or_deleted_user_rejected(self):
        valid_token = PasswordResetToken.for_user(self.user)
        
        tampered_token = str(valid_token)[:-4] + "abcd"
        
        with override_settings(
            SIMPLE_JWT={"PASSWORD_RESET_TOKEN_LIFETIME": timedelta(seconds=-10)}
        ):
            pass
        
        expired_token_obj = PasswordResetToken.for_user(self.user)
        expired_token_obj.set_exp(lifetime=timedelta(seconds=-10))
        expired_token = str(expired_token_obj)
        
        wrong_type_token = str(AccessToken.for_user(self.user))
        
        missing_claim_token_obj = PasswordResetToken.for_user(self.user)
        del missing_claim_token_obj["pwd_hash"]
        missing_claim_token = str(missing_claim_token_obj)
        
        bad_tokens = [
            tampered_token,
            expired_token,
            wrong_type_token,
            missing_claim_token,
            "completely-invalid-token",
        ]
        
        for bad_token in bad_tokens:
            resp = self.client.post(
                self._confirm_url(bad_token),
                self._valid_payload(),
                format="json"
            )
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.initial_password))
    
    def Deleted_or_non_existent_user(self):
        temp_user = User.objects.create_user(
            username="deletedresetuser",
            email="deletedreset@example.com",
            password=self.initial_password,
        )
        
        deleted_user_token = str(PasswordResetToken.for_user(temp_user))
        temp_user.delete()
        
        deleted_resp = self.client.post(
            self._confirm_url(deleted_user_token),
            self._valid_payload(),
            format="json"
        )
        self.assertEqual(deleted_resp.status_code, status.HTTP_400_BAD_REQUEST)
    
    def test_mismatched_missing_or_policy_invalid_passwords_rejected(self):
        token = str(PasswordResetToken.for_user(self.user))

        invalid_payloads = [
            {"confirm_password": "DifferentPassword789$"},
            {},
            {"new_password": ""},
            {"confirm_password": ""},
            {"new_password": "weak", "confirm_password": "weak"},
            {"new_password": "nouppercase1!", "confirm_password": "nouppercase1!"},
        ]
        
        for payload in invalid_payloads:
            resp = self.client.post(
                self._confirm_url(token),
                payload,
                format="json"
            )
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.initial_password))
    
    def test_ip_throttle_rejects_excessive_attempts(self):
        token = str(PasswordResetToken.for_user(self.user))
        url = self._confirm_url(token)
        payload = self._valid_payload(confirm_password="MismatchPassword1")
        
        limit = 10
        for _ in range(limit):
            resp = self.client.post(
                url,
                payload,
                format="json",
                REMOTE_ADDR="198.51.100.77",
            )
            self.assertNotEqual(resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        
        
        blocked_resp = self.client.post(
            url,
            payload,
            format="json",
            REMOTE_ADDR="198.51.100.77",
        )
        self.assertEqual(blocked_resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        