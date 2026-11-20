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