"""Celery tasks for periodically checking favorite-city weather alerts."""

import logging

from celery import shared_task

from favorites.models import FavoriteCity
from favorites.services import process_favorite_city_alert
from weather.exceptions.exceptions import WeatherProviderError
from weather.services import get_current_weather

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def check_favorite_city_alerts(self):
    """Check verified users' favorite cities and create eligible alerts.

    Weather is fetched once per unique city, then evaluated for every favorite
    associated with that city. Provider failures are logged and skipped when
    other lookups succeed. If all lookups fail, the task retries up to three
    times with the configured delay.

    Returns:
        A summary containing the number of cities checked, provider errors,
        and alerts created. An empty set of eligible favorites returns zeroes.

    Raises:
        celery.exceptions.Retry: When every weather lookup fails and Celery
            schedules another attempt.
    """
    favorites = list(
        FavoriteCity.objects.filter(user__is_verified=True).select_related(
            "user", "user__profile", "city"
        )
    )
    if not favorites:
        return {"cities_checked": 0, "alerts_created": 0}

    cities_by_id = {fav.city.id: fav.city for fav in favorites}
    weather_by_city_id = {}
    provider_errors = 0

    for city_id, city in cities_by_id.items():
        try:
            payload = get_current_weather(city)
            temp_c = payload["temperature"]["current"]
            weather_by_city_id[city_id] = float(temp_c)
        except WeatherProviderError as exc:
            provider_errors += 1
            logger.warning(
                "Weather provider error while checking alerts for city_id=%s: %s",
                city_id,
                type(exc).__name__,
            )

    alerts_created = 0
    for fav in favorites:
        temp_c = weather_by_city_id.get(fav.city_id)
        if temp_c is None:
            continue
        alert = process_favorite_city_alert(fav, temp_c)
        if alert is not None:
            alerts_created += 1

    if weather_by_city_id == {} and provider_errors > 0:
        raise self.retry(exc=WeatherProviderError("All city weather lookups failed"))

    return {
        "cities_checked": len(weather_by_city_id),
        "provider_errors": provider_errors,
        "alerts_created": alerts_created,
    }
