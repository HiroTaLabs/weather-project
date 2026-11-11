from rest_framework.throttling import UserRateThrottle


class ActivationEmailThrottle(UserRateThrottle):
    """Limit activation-email requests per authenticated user."""

    rate = "3/hour"
