from rest_framework import throttling
from ipware import get_client_ip
from django.conf import settings


def _resolve_client_ip(request):
    """Extract client IP safely, trusting forwarding headers only from known proxies."""
    trusted_proxies = getattr(settings, "IPWARE_TRUSTED_PROXY_IPS", [])
    peer = request.META.get("REMOTE_ADDR")

    if not trusted_proxies or peer not in trusted_proxies:
        return peer or super().get_ident(request)

    client_ip, _ = get_client_ip(
        request,
        proxy_trusted_ips=trusted_proxies,
        strict=True
    )

    return client_ip or peer


class WeatherAnonThrottle(throttling.SimpleRateThrottle):
    """Rate-limit anonymous requests per client IP."""
    rate = "30/minute"
    scope = "weather_anon"

    def get_cache_key(self, request, view):
        user = getattr(request, "user", None)

        if user is not None and user.is_authenticated:
            return None

        ident = _resolve_client_ip(request)
        if not ident:
            return None

        return self.cache_format % {"scope": self.scope, "ident": ident}


class WeatherUserThrottle(throttling.UserRateThrottle):
    """Rate-limit authenticated requests per user account."""
    rate = "120/minute"
    scope = "weather_user"
