from django.contrib import admin

from favorites.models import FavoriteCity


@admin.register(FavoriteCity)
class FavoriteCityAdmin(admin.ModelAdmin):
    """Provide searchable, filterable admin access to favorite records."""

    list_display = ("id", "user", "city", "created_at")
    list_select_related = ("user", "city")
    search_fields = (
        "user__email",
        "user__username",
        "city__name",
        "city__country",
    )
    list_filter = ("city__country", "created_at")
    autocomplete_fields = ("user", "city")
    readonly_fields = ("created_at",)
