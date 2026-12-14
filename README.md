# Weather API

A weather-service backend built with Django and Django REST Framework (DRF). It provides a normalized proxy between a React frontend and OpenWeatherMap, with account authentication, city lookup, and metric/imperial weather responses.

## Project Goals

- Act as a backend proxy between the React frontend and an external weather provider, such as OpenWeatherMap.
- Normalize provider responses into a stable, frontend-friendly JSON format using DRF serializers and validation.
- Cache weather data with Redis to reduce duplicate requests and stay within external API rate limits; use DRF throttling to protect weather endpoints.
- Support user accounts with JWT authentication, personal favorite cities, and permissions that restrict users to their own data.
- Add configurable weather alerts and asynchronous email or notification delivery with Celery.

> **Development status:** OpenWeatherMap current-weather and forecast proxy endpoints, payload normalization, unit conversion, provider-error handling, JWT authentication, user profiles, and city lookup are implemented. Account endpoints have throttling. Persistent Redis weather caching and weather-endpoint throttling are the next issue. Favorites and Celery-based alerts remain planned.

## Implemented Features

- OpenWeatherMap client for current weather and forecast, requesting provider data in metric units.
- Normalized API response shapes, including city timezone and sun data, weather conditions, temperatures, atmosphere, wind, and precipitation.
- Metric and imperial response conversion with explicit unit labels.
- Provider error translation into stable API status codes and generic client-facing messages.
- User accounts with JWT and session authentication, profiles, and unit preferences.
- Public city listing with pagination and case-insensitive name-prefix search.
- IP/identifier-based throttling for selected account endpoints.
- Tests for clients, normalizers, services, serializers, views, and end-to-end weather flows.

Weather results are not yet persistently cached. The configured Django cache currently uses local memory; it is not Redis and is not being used to cache weather responses.

## Current Stack

- Python 3.12
- Django 6.1
- Django REST Framework
- Django REST Framework Simple JWT
- MySQL 8.4
- Docker and Docker Compose
- OpenWeatherMap API

Redis is the focus of the next development issue. Celery remains planned for the alerts milestone.

## Prerequisites

- Docker Engine
- Docker Compose (the `docker compose` command)
- An OpenWeatherMap API key

## Quick Start

1. Clone the repository and change into the project directory.
2. Create a `.env` file in the project root with the settings below. Use a unique secret key and strong local database passwords.

	```dotenv
	SECRET_KEY=replace-with-a-long-random-secret
	DEBUG=True

	MYSQL_DATABASE=weather_db
	MYSQL_USER=weather_user
	MYSQL_PASSWORD=replace-with-a-strong-password
	MYSQL_ROOT_PASSWORD=replace-with-a-strong-root-password

	OPENWEATHER_API_KEY=your-openweathermap-api-key
	```

3. Build the backend image and start the services:

	```bash
	docker compose up --build
	```

4. In another terminal, apply Django migrations:

	```bash
	docker compose exec backend python manage.py migrate
	```

The backend development server will be available at <http://localhost:8000/>. Stop the services with `Ctrl+C`; to remove the containers, run `docker compose down`. The MySQL data volume is retained when containers are stopped or removed.

## Weather API

- `GET /api/weather/current/?city=<city_id>` returns current weather.
- `GET /api/weather/forecast/?city=<city_id>` returns the forecast.
- Both endpoints accept an optional `units=metric` or `units=imperial` query parameter. If omitted, the authenticated user's profile preference is used; otherwise the response defaults to metric.
- `GET /api/locations/cities/` lists available cities. It supports pagination and a `search` query parameter for case-insensitive name-prefix search.

## Configuration Notes

- Keep `.env` out of version control. Do not commit production secrets.
- The current Compose setup runs Django's development server; use a production-ready application server and deployment configuration before deploying publicly.
- Set `OPENWEATHER_API_KEY` in `.env` to enable weather requests.
- Provider data is requested and normalized in metric units; serializers convert values for the requested response units.
- Weather responses currently do not use Redis or another persistent cache. Account throttles currently use the configured local-memory cache.

## Development Roadmap

1. **OpenWeatherMap integration and proxy:** Implemented — current weather and forecast, normalization, unit-aware serialization, and provider error handling.
2. **Adding Redis Caching and DRF Throttling:** Next — add Redis to Compose, cache normalized weather responses with defined TTLs, report cache hits accurately, and configure/test throttling for weather endpoints.
3. **Favorites and custom permissions:** Planned — let authenticated users manage their own favorite cities and restrict access to user-owned resources.
4. **Weather alerts and asynchronous tasks:** Planned — configure alert rules and use Celery for scheduled checks and email/notification delivery.
