from rest_framework.throttling import UserRateThrottle


class FavoritesWriteThrottle(UserRateThrottle):
    scope = "favorites_write"
