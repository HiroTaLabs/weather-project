import logging
from decimal import Decimal
from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from django.core.mail import send_mail

from .models import WeatherAlert

logger = logging.getLogger(__name__)


def evaluate_temperature_alert(temperature_c: float) -> str | None:
    """Determine whether a Celsius temperature meets a configured alert limit.

    Args:
        temperature_c: Current city temperature in degrees Celsius.

    Returns:
        The cold or heat alert type when a threshold is reached; otherwise None.
    """
    freezing_c = getattr(settings, "WEATHER_ALERT_FREEZING_C", 0.0)
    heat_c = getattr(settings, "WEATHER_ALERT_HEAT_C", 30.0)

    if temperature_c <= freezing_c:
        return WeatherAlert.AlertType.COLD
    if temperature_c >= heat_c:
        return WeatherAlert.AlertType.HEAT

    return None


def _has_recent_alert(
    user,
    favorite_city,
    alert_type: str,
    cooldown_hours: int = 12,
    *,
    sent_email_only: bool = False,
) -> bool:
    """Check for a matching alert within the cooldown window.

    Args:
        user: Owner whose alerts should be checked.
        favorite_city: Favorite-city record associated with the alert.
        alert_type: Cold or heat alert type to match.
        cooldown_hours: Age limit, in hours, for an alert considered recent.
        sent_email_only: If true, only match alerts whose email was sent.

    Returns:
        True when a matching alert exists in the configured time window.
    """
    cutoff = timezone.now() - timedelta(hours=cooldown_hours)
    filters = {
        "user": user,
        "favorite_city": favorite_city,
        "alert_type": alert_type,
        "created_at__gte": cutoff,
    }
    if sent_email_only:
        filters["sent_email"] = True
    return WeatherAlert.objects.filter(**filters).exists()


def should_create_alert(
    user, favorite_city, alert_type: str, cooldown_hours: int = 12
) -> bool:
    """Return whether cooldown rules allow creating this alert type."""
    return not _has_recent_alert(
        user, favorite_city, alert_type, cooldown_hours=cooldown_hours
    )


def should_send_alert_email(
    user, favorite_city, alert_type: str, cooldown_hours: int = 12
) -> bool:
    """Check verification, email preferences, and sent-alert cooldowns.

    Returns true only for verified users who enabled weather emails and do not
    already have a recently emailed alert of this type for this favorite city.
    """
    profile = getattr(user, "profile", None)
    if not getattr(user, "is_verified", False):
        return False
    if not getattr(profile, "email_weather_updates", False):
        return False
    return not _has_recent_alert(
        user,
        favorite_city,
        alert_type,
        cooldown_hours=cooldown_hours,
        sent_email_only=True,
    )


def send_weather_alert_email(user, city, alert_type: str, temperature_c: float) -> bool:
    """Send a weather-alert email and report whether the backend accepted it.

    Missing email addresses and delivery exceptions result in False. Failures
    are logged without including the message content or recipient address.

    Args:
        user: Alert recipient.
        city: City associated with the alert.
        alert_type: Cold or heat alert classification.
        temperature_c: Triggering temperature in degrees Celsius.

    Returns:
        True if Django's mail backend reports a successfully sent message.
    """
    if not getattr(user, "email", None):
        return False

    label = "Cold / Freezing" if alert_type == WeatherAlert.AlertType.COLD else "Heat"
    subject = f"Weather Alert ({label}): {city.name}"
    message = (
        f"Hello {user.username},\n\n"
        f"A {label.lower()} alert was triggered for {city.name} "
        f"({temperature_c:.1f} °C)."
    )
    from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "from@example.com")

    try:
        sent_count = send_mail(
            subject=subject,
            message=message,
            from_email=from_email,
            recipient_list=[user.email],
            fail_silently=False,
        )
        return sent_count > 0
    except Exception as exc:
        logger.warning(
            "Failed to send weather alert email for user_id=%s city_id=%s: %s",
            user.pk,
            city.pk,
            type(exc).__name__,
        )
        return False


def process_favorite_city_alert(
    favorite_city,
    temperature_c: float,
    cooldown_hours: int = 12,
) -> WeatherAlert | None:
    """Evaluate a favorite city's temperature and create/send an alert if needed.

    Temperatures outside configured thresholds are ignored. Matching alerts
    within the cooldown are not duplicated. When the user's profile permits
    email delivery, a notification is attempted and the alert's ``sent_email``
    flag is updated after successful delivery.

    Args:
        favorite_city: Favorite-city record and alert owner.
        temperature_c: Current temperature in degrees Celsius.
        cooldown_hours: Minimum interval between equivalent alerts.

    Returns:
        The created ``WeatherAlert`` or None if no alert should be created.
    """
    alert_type = evaluate_temperature_alert(temperature_c)
    if alert_type is None:
        return None

    user = favorite_city.user
    city = favorite_city.city

    if not should_create_alert(
        user=user,
        favorite_city=favorite_city,
        alert_type=alert_type,
        cooldown_hours=cooldown_hours,
    ):
        return None

    alert = WeatherAlert.objects.create(
        user=user,
        favorite_city=favorite_city,
        alert_type=alert_type,
        temperature_c=Decimal(str(round(temperature_c, 2))),
        sent_email=False,
    )

    if should_send_alert_email(
        user, favorite_city, alert_type, cooldown_hours=cooldown_hours
    ):
        sent = send_weather_alert_email(user, city, alert_type, temperature_c)
        if sent:
            alert.sent_email = True
            alert.save(update_fields=["sent_email"])

    return alert
