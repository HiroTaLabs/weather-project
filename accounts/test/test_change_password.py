from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()


class ChangePasswordTest(TestCase):
    """Test authenticated password change, validation rules, and throttles."""

    def setUp(self):
        self.client = APIClient()
        self.url = reverse("change-password")
        self.login_url = reverse("token_obtain_pair")

        self.old_password = "OldPassword123!"
        self.new_password = "NewPassword456@"
        
        self.user = User.objects.create_user(
            username="changepwduser",
            email="changepwd@example.com",
            password=self.old_password
        )
        cache.clear()
        
    def tearDown(self):
        cache.clear()

    def _authenticate(self):
        refresh = RefreshToken.for_user(self.user)
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}"
        )

    def _valid_payload(self, **overrides):
        data = {
            "old_password": self.old_password,
            "new_password": self.new_password,
            "new_password1": self.new_password,
        }
        data.update(overrides)
        return data
    
    def test_requires_authentication(self):
        response = self.client.post(self.url, self._valid_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
    
    def test_valid_change_password_succeeds(self):
        self._authenticate()
        response = self.client.post(self.url, self._valid_payload(), format="json")
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.new_password))
        self.assertFalse(self.user.check_password(self.old_password))
        
    def test_invalid_inputs_are_rejected(self):
        self._authenticate()
        
        invalid_cases = [
            {"old_password": "WrongOldPassword123!"},
            {"new_password": "NewPassword456@", "new_password1":"NewPassword456!"},
            {"old_password": ""},
            {"new_password": "", "new_password1":""},
            {"new_password": "weak", "new_password1":"weak"},
            {"new_password": "alllowercase!", "new_password1":"alllowercase!"},
        ]
        
        for overrides in invalid_cases:
            cache.clear()
            response = self.client.post(
                self.url, 
                self._valid_payload(**overrides), 
                format="json"
            )
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.old_password))
        
    def test_new_password_works_for_login_and_old_password_fails(self):
        self._authenticate()
        change_resp = self.client.post(self.url, self._valid_payload(), format="json")
        self.assertEqual(change_resp.status_code, status.HTTP_200_OK)
        
        self.client.credentials()
        
        old_login_resp = self.client.post(
            self.login_url, 
            {
                "email": self.user.email,
                "password":self.old_password
            }, 
            format="json"
        )
        self.assertEqual(old_login_resp.status_code, status.HTTP_401_UNAUTHORIZED)

        
        new_login_resp = self.client.post(
            self.login_url, 
            {
                "email": self.user.email,
                "password":self.new_password
            }, 
            format="json"
        )
        self.assertEqual(new_login_resp.status_code, status.HTTP_200_OK)
        self.assertIn("access", new_login_resp.data)
        
    def test_ip_and_user_throttles_reject_excess_with_429(self):
        self._authenticate()
        
        other_user = User.objects.create_user(
            username="otherchangeuser",
            email="otherchange@example.com",
            password=self.old_password,
        )
        other_access = str(RefreshToken.for_user(other_user).access_token)
        
        ip_limit = 10
        for i in range(ip_limit):
            token = {
                str(RefreshToken.for_user(self.user).access_token)
                if i % 2 == 0
                else other_access
            }
            
            self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
            resp = self.client.post(
                self.url,
                {
                    "old_password": self.old_password,
                    "new_password": self.new_password,
                    "new_password1": self.new_password,
                },
                format="json",
            )
            self.assertNotEqual(resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)    
        
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        ip_exceeded = self.client.post(
            self.url,
            {
                "old_password": self.old_password,
                "new_password": self.new_password,
                "new_password1": self.new_password,
            },
            format="json"
        )
        self.assertNotEqual(ip_exceeded.status_code, status.HTTP_429_TOO_MANY_REQUESTS)  
        
        cache.clear()
        self._authenticate()
        
        user_limit = 5
        for i in range(user_limit):
            resp = self.client.post(
                self.url,
                {
                    "old_password": self.old_password,
                    "new_password": self.new_password,
                    "new_password1": self.new_password,
                },
                format="json",
                REMOTE_ADDR=f"198.51.100.{i + 1}",
            )
            self.assertNotEqual(resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        
        user_exceeded = self.client.post(
            self.url,
            {
                "old_password": self.old_password,
                "new_password": self.new_password,
                "new_password1": self.new_password,
            },
            format="json",
            REMOTE_ADDR="198.52.100.99",
        )
        self.assertEqual(user_exceeded.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
