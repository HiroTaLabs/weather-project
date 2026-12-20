from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from favorites.models import FavoriteCity

from .models import CustomUser, Profile


class FavoriteCityInline(admin.TabularInline):
    """Show a user's favorite cities inline on the user admin page."""

    model = FavoriteCity
    extra = 0
    autocomplete_fields = ("city",)
    readonly_fields = ("created_at",)


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    """Admin configuration for email-authenticated users."""

    list_display = (
        "email",
        "username",
        "is_active",
        "is_verified",
        "is_staff",
    )
    list_filter = ("is_active", "is_verified", "is_staff", "is_superuser")
    search_fields = ("email", "username")
    ordering = ("email",)
    readonly_fields = ("last_login", "date_joined", "create_at", "update_at")

    inlines = [FavoriteCityInline]

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("username", "first_name", "last_name")}),
        ("Account status", {"fields": ("is_active", "is_verified")}),
        (
            "Permissions",
            {"fields": ("is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        (
            "Important dates",
            {"fields": ("last_login", "date_joined", "create_at", "update_at")},
        ),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "username", "password1", "password2"),
            },
        ),
    )


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    """Admin configuration for user weather preferences."""

    list_select_related = ("user", "city")
    list_display = (
        "user",
        "city",
        "preferred_units",
        "email_weather_updates",
        "updated_at",
    )
    list_filter = ("preferred_units", "email_weather_updates")
    search_fields = ("user__email", "user__username", "city__name")
    autocomplete_fields = ("user", "city")
