from rest_framework import throttling
from ipware import get_client_ip
from django.conf import settings


class BaseIPThrottle(throttling.SimpleRateThrottle):
    """Apply an IP-based limit to anonymous and authenticated requests.

    Unlike ``AnonRateThrottle``, this throttle does not skip authenticated
    requests, so it can also provide an IP-wide limit alongside user limits.
    """

    def get_ident(self, request):
        trusted_proxies = settings.IPWARE_TRUSTED_PROXY_IPS

        # Never trust client-supplied forwarding headers when no proxy is
        # explicitly trusted. REMOTE_ADDR is supplied by the socket connection.
        if not trusted_proxies:
            return request.META.get("REMOTE_ADDR") or super().get_ident(request)

        client_ip, _ = get_client_ip(
            request,
            proxy_trusted_ips=trusted_proxies,
            strict=True,
        )
        # If the proxy chain is not trusted/valid, group requests by the
        # immediate peer instead of falling back to an untrusted header.
        return (
            client_ip or request.META.get("REMOTE_ADDR") or super().get_ident(request)
        )

    def get_cache_key(self, request, view):
        """Build a scoped cache key from this request's client IP."""
        ident = self.get_ident(request)
        if ident is None:
            return None

        return self.cache_format % {"scope": self.scope, "ident": ident}


class SignUpThrottle(BaseIPThrottle):
    """Limit account creation attempts per client IP."""

    rate = "5/hour"
    scope = "sign_up"


class LoginIPThrottle(BaseIPThrottle):
    """Limit all login attempts from a client IP."""

    rate = "10/minute"
    scope = "login_ip"


class LoginIdentifierThrottle(BaseIPThrottle):
    """Limit login attempts per IP and submitted account identifier."""

    rate = "5/minute"
    scope = "login_identifier"

    def get_cache_key(self, request, view):
        identifier = request.data.get("email") or request.data.get("username")
        if not identifier:
            return super().get_cache_key(request, view)

        ident = f"{self.get_ident(request)}-{str(identifier).strip().lower()}"
        return self.cache_format % {"scope": self.scope, "ident": ident}


class PasswordResetIPThrottle(BaseIPThrottle):
    """Limit password-reset requests per client IP."""

    rate = "5/hour"
    scope = "ip_password_reset"


class PasswordResetThrottle(BaseIPThrottle):
    """Limit password-reset requests per IP and submitted email address."""

    rate = "5/hour"
    scope = "password_reset"

    def get_cache_key(self, request, view):
        email = request.data.get("email")

        if email:
            ident = f"{self.get_ident(request)}-{str(email).strip().lower()}"
            return self.cache_format % {"scope": self.scope, "ident": ident}

        return super().get_cache_key(request, view)


class PasswordResetConfirmIPThrottle(BaseIPThrottle):
    """Limit password-reset confirmation attempts per client IP."""

    rate = "10/hour"
    scope = "password_reset_confirm"


class ActivationConfirmIPThrottle(BaseIPThrottle):
    """Limit public email-activation confirmation attempts per client IP."""

    rate = "10/hour"
    scope = "activation_confirm"


class PasswordChangeIPThrottle(BaseIPThrottle):
    """Limit password-change attempts from a client IP."""

    rate = "10/hour"
    scope = "password_change_ip"


class PasswordChangeUserThrottle(throttling.UserRateThrottle):
    """Limit password-change attempts for each authenticated account."""

    rate = "5/hour"
    scope = "password_change_user"


class ActivationEmailByIPThrottle(BaseIPThrottle):
    """Limit activation-email requests per client IP."""

    scope = "ip_activation_email"
    rate = "3/hour"


class ActivationEmailThrottle(throttling.UserRateThrottle):
    """Limit activation-email requests per authenticated user."""

    scope = "activation_email"
    rate = "3/hour"
