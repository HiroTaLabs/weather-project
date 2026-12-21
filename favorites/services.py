from datetime import timedelta
from django.conf import settings
from django.utils import timezone

from .models import WeatherAlert


def evaluate_temperature_alert(temperature_c: float) -> str | None:
    freezing_c = getattr(settings, "WEATHER_ALERT_FREEZING_C", 0.0)
    heat_c = getattr(settings, "WEATHER_ALERT_HEAT_C", 30.0)

    if temperature_c <= freezing_c:
        return WeatherAlert.AlertType.COLD
    if temperature_c >= heat_c:
        return WeatherAlert.AlertType.HEAT

    return None


def should_create_alert(
    user,
    favorite_city,
    alert_type: str,
    cooldown_hours: int = 12
) -> bool:

    cutoff = timezone.now() - timedelta(hours=cooldown_hours)
    return not WeatherAlert.objects.filter(
        user=user,
        favorite_city=favorite_city,
        alert_type=alert_type,
        created_at__gte=cutoff
    ).exists()
