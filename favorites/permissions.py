from rest_framework.permissions import BasePermission


class IsOwner(BasePermission):
    """Allow access only to the owner of a favorite city record."""

    def has_object_permission(self, request, view, obj):
        return bool(
            request.user
            and request.user.is_authenticated
            and obj.user_id == request.user.id
        )
