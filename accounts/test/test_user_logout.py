from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()

class LogOutTest(TestCase):
    """Test logout authentication, refresh-token blacklisting, and ownership."""

    def setUp(self):
        """Create an API client, endpoint URLs, and a test account."""
        self.client = APIClient()
        self.logout_url = reverse("logout")
        self.refresh_url = reverse("token_refresh")
        
        self.password = "StrongPassword123!"
                
        self.user = User.objects.create_user(
            username="logoutuser",
            email="logout@example.com",
            password=self.password
        )
        
    def _auth_client_with_tokens(self):
        """Authenticate the client and return its refresh and access tokens.

        Returns:
            A tuple containing the refresh token string and access token string.
        """
        refresh = RefreshToken.for_user(self.user)
        access = str(refresh.access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        return str(refresh), access
    
    def test_anonymous_request_is_rejected(self):
        """Reject logout requests that do not include an authenticated user."""
        refresh = str(RefreshToken.for_user(self.user))
        response = self.client.post(
            self.logout_url,
            {"refresh": refresh},
            format="json",
        )
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        
    def test_authenticated_logout_blacklists_refresh_token_and_blocks_refresh(self):
        """Blacklist the current user's refresh token and prevent its reuse."""
        refresh_token, _ = self._auth_client_with_tokens()
        
        logout_response = self.client.post(
            self.logout_url,
            {"refresh": refresh_token},
            format="json",
        )
        self.assertEqual(logout_response.status_code, status.HTTP_205_RESET_CONTENT)
        
        
        refresh_response = self.client.post(
            self.refresh_url,
            {"refresh": refresh_token},
            format="json",
        )
        self.assertEqual(refresh_response.status_code, status.HTTP_401_UNAUTHORIZED)
        
    def test_missing_or_invalid_refresh_token_is_rejected(self):
        """Reject logout payloads with missing, empty, or malformed tokens."""
        self._auth_client_with_tokens()

        invalid_payloads = [
            {},
            {"refresh": ""},
            {"refresh": "invalid.refresh.token"},
        ]

        for payload in invalid_payloads:
            response = self.client.post(self.logout_url, payload, format="json")
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_user_cannot_blacklist_another_users_refresh_token(self):
        """Prevent a user from revoking another account's refresh token."""
        other_user = User.objects.create_user(
            username="otheruser",
            email="other@example.com",
            password=self.password,
        )
        self._auth_client_with_tokens()
        other_refresh = str(RefreshToken.for_user(other_user))

        logout_response = self.client.post(
            self.logout_url,
            {"refresh": other_refresh},
            format="json",
        )
        self.assertEqual(logout_response.status_code, status.HTTP_400_BAD_REQUEST)

        refresh_response = self.client.post(
            self.refresh_url,
            {"refresh": other_refresh},
            format="json",
        )
        self.assertEqual(refresh_response.status_code, status.HTTP_200_OK)