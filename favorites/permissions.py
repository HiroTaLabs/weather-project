from rest_framework.permissions import BasePermission


class IsOwner(BasePermission):
    """Allow an authenticated user to access only their favorite record.

    Favorite views also filter their querysets by the requesting user, so a
    request for another user's favorite normally returns 404 before this object
    permission is checked. This permission is an additional defense in depth
    guard in case a view later exposes a broader queryset or reuses this
    permission elsewhere.
    """

    def has_object_permission(self, request, view, obj):
        """Return whether the request user owns the favorite object."""
        return bool(
            request.user
            and request.user.is_authenticated
            and obj.user_id == request.user.id
        )
