from rest_framework.throttling import UserRateThrottle


class FavoritesWriteThrottle(UserRateThrottle):
    """Limit authenticated favorite creation and deletion by user scope."""

    scope = "favorites_write"
