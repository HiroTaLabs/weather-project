from django.contrib import admin

from .models import City


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    """Admin configuration for the imported city dataset."""

    list_display = ("name", "country", "geoname_id", "lat", "lon")
    list_filter = ("country",)
    search_fields = ("name", "country", "geoname_id")
    ordering = ("name",)
