from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from django.core.mail import send_mail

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


def should_send_alert_email(
    user,
    favorite_city,
    alert_type: str,
    cooldown_hours: int = 12
) -> bool:

    profile = getattr(user, "profile", None)
    if not getattr(user, "is_verified", False):
        return False
    if not getattr(profile, "email_weather_updates", False):
        return False

    cutoff = timezone.now() - timedelta(hours=cooldown_hours)
    already_emailed = WeatherAlert.objects.filter(
        user=user,
        favorite_city=favorite_city,
        alert_type=alert_type,
        sent_email=True,
        created_at__gte=cutoff,
    ).exists()
    return not already_emailed


def send_weather_alert_email(user, city, alert_type: str, temperature_c: float) -> bool:
    """Send a weather threshold email and return whether delivery succeeded."""
    label = "Cold / Freezing" if alert_type == WeatherAlert.AlertType.COLD else "Heat"
    subject = f"Weather Alert ({label}): {city.name}"
    message = (
        f"Hello {user.username},\n\n"
        f"A {label.lower()} alert was triggered for {city.name} "
        f"({temperature_c:.1f} °C)."
    )

    from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "from@example.com")
    sent_count = send_mail(
        subject=subject,
        message=message,
        from_email=from_email,
        recipient_list=[user.email],
        fail_silently=False
    )
    return sent_count > 0
