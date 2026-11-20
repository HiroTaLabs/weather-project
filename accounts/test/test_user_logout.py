from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()

class LogOutTest(TestCase):
    def setUp(self):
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
        refresh = RefreshToken.for_user(self.user)
        access = str(refresh.access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        return str(refresh), access
    
    def test_anonymous_request_is_rejected(self):
        refresh = str(RefreshToken.for_user(self.user))
        response = self.client.post(
            self.logout_url,
            {"refresh": refresh},
            format="json",
        )
        
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)