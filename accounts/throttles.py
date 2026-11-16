from rest_framework import throttling
from ipware import get_client_ip

class BaseIPThrottle(throttling.AnonRateThrottle):
    def get_ident(self, request):
        client_ip, is_routable = get_client_ip(request)
        return client_ip or super().get_ident(request)

class PasswordResetIPThrottle(BaseIPThrottle):
    rate = "5/hour"
    scope = "ip_password_reset"
        

class PasswordResetThrottle(BaseIPThrottle):
    rate = "5/hour"
    scope = "password_reset"
    
    def get_cache_key(self, request, view):
        email = request.data.get("email")
        
        if email:
            ident = f"{self.get_ident(request)}-{email.lower()}"
            return self.cache_format % {
                "scope": self.scope,
                "ident": ident
            }
        
        return super().get_cache_key(request, view)

class ActivationEmailThrottle(throttling.UserRateThrottle):
    """Limit activation-email requests per authenticated user."""

    scope = "activation_email"
    rate = "3/hour"
