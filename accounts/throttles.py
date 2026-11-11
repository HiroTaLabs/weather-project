from rest_framework.throttling import UserRateThrottle


class ActivationEmailThrottle(UserRateThrottle):
    """Limit each authenticated user to three activation emails per hour."""

    rate = "3/hour"
