# Weather API

A weather backend built with Django and Django REST Framework (DRF). It sits between a frontend (a React app is planned) and OpenWeatherMap: it fetches weather data, normalizes it into a stable JSON shape, caches it in Redis, and serves it through its own authenticated and throttled API. Users can register, save favorite cities, and receive temperature alerts by in-app notification and email.

This is a learning project. The goal is clean API design, not a production deployment.

## Features

- **Weather proxy:** current weather and the 5-day forecast (3-hour steps) from OpenWeatherMap, requested by city ID from the project's own city table.
- **Normalized responses:** provider payloads are converted to a clean, frontend-friendly format by DRF serializers (`to_representation`), including city timezone, sun times, conditions, temperature, atmosphere, wind and precipitation.
- **Units:** metric or imperial per request, or from the user's profile preference.
- **Redis caching:** normalized metric payloads are cached per city with configurable TTLs, so repeated requests do not reach OpenWeatherMap. Each response reports `source.cached`.
- **Throttling:** per-IP and per-user limits on weather, favorites and all account endpoints. Forwarding headers are ignored unless a proxy is explicitly trusted.
- **Accounts:** email-based custom user model, JWT authentication (Simple JWT) with refresh-token blacklist, password change and reset, email verification, and profile management (name, email, home city, unit and alert preferences).
- **Cities:** cities with a population above 15,000, imported from the GeoNames `cities15000` dataset, with a public paginated list and name-prefix search.
- **Favorites:** each user can save up to 5 cities, with owner-only access enforced by a custom permission and an owner-filtered queryset.
- **Weather alerts:** a Celery Beat task checks favorite cities and creates cold or heat alerts, with optional email delivery.
- **Provider error handling:** provider failures become stable 502/503/504 responses with generic messages, so provider details and the API key never reach clients.
- **API docs:** OpenAPI schema with Swagger UI and ReDoc (drf-spectacular).

## Tech Stack

| Area | Technology |
|---|---|
| Language | Python 3.12 |
| Framework | Django 6.1, Django REST Framework 3.18 |
| Auth | djangorestframework-simplejwt (with token blacklist) |
| Database | MySQL 8.4 |
| Cache and broker | Redis 7 |
| Background jobs | Celery 5.7 (worker and beat) |
| API docs | drf-spectacular |
| Client IP detection | django-ipware |
| Tooling | Docker Compose, flake8, black |

## Project Structure

| App | Responsibility |
|---|---|
| `config/` | Settings, root URLs, Celery app |
| `accounts/` | Custom user, profile, JWT login, sign-up, logout, password flows, email verification, account throttles |
| `locations/` | `City` model, public city list, `load_cities` management command |
| `weather/` | OpenWeatherMap client, normalizers, cache-aware services, unit conversion, serializers, weather throttles, provider-error handling |
| `favorites/` | Favorite cities, owner permission, weather alerts, alert service and Celery task |

## Quick Start

### Prerequisites

- Docker Engine and Docker Compose (the `docker compose` command)
- An [OpenWeatherMap API key](https://openweathermap.org/api) (the free plan is enough)

### Setup

1. Clone the repository and change into the project directory (the one containing `manage.py` and `docker-compose.yml`).

2. Create your environment file:

   ```bash
   cp .env.example .env
   ```

   Fill in `SECRET_KEY`, `DEBUG`, the four `MYSQL_*` values and `OPENWEATHER_API_KEY`.

   > **Important:** delete or comment out every variable you leave blank (`DEFAULT_FROM_EMAIL`, `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`). A blank value counts as set and overrides the built-in default. Docker Compose already supplies the Redis and Celery URLs to the containers.

3. Build and start all services (MySQL, Redis, the Django backend, a Celery worker and Celery Beat):

   ```bash
   docker compose up --build
   ```

4. In another terminal, apply migrations and import the cities:

   ```bash
   docker compose exec backend python manage.py migrate
   docker compose exec backend python manage.py load_cities
   ```

   `load_cities` downloads the GeoNames dataset, so the container needs internet access. It is safe to run again; existing cities are kept.

5. Optional: create an admin user.

   ```bash
   docker compose exec backend python manage.py createsuperuser
   ```

The API is now available at <http://localhost:8000/>.

| URL | Description |
|---|---|
| `/api/schema/swagger-ui/` | Interactive API documentation |
| `/api/schema/redoc/` | ReDoc documentation |
| `/api/schema/` | OpenAPI schema |
| `/admin/` | Django admin |

Stop the services with `Ctrl+C`. `docker compose down` removes the containers; the MySQL volume is kept.

## API Reference

The Swagger UI is the authoritative reference. This is an overview.

### Authentication (`/api/accounts/`)

| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `sign-up/` | No | Create an account; returns the user and a JWT pair |
| POST | `token/` | No | Log in with `email` and `password`; returns access and refresh tokens |
| POST | `token/refresh/` | No | Exchange a refresh token for a new access token |
| POST | `token/verify/` | No | Check that a token is valid |
| POST | `logout/` | Yes | Blacklist a refresh token |
| POST | `change-password/` | Yes | Change the current user's password |
| POST | `reset-password/` | No | Request a reset email (the response is the same whether or not the account exists) |
| GET | `reset-password/confirm/<token>/` | No | Check that an emailed reset token is still valid |
| POST | `reset-password/confirm/<token>/` | No | Set a new password using the emailed token |
| POST | `send-activation/`, `resend-activation/` | Yes | Send an email-verification link |
| GET | `send-activation/confirm/<token>/` | No | Verify the account from the emailed link |

Send the access token as `Authorization: Bearer <token>`. Access tokens last 60 minutes and refresh tokens 7 days.

### Profile (`/api/accounts/profile/`)

| Method | Description |
|---|---|
| GET | Return the current user's profile |
| PATCH | Update the profile (partial update) |

Editable fields: `first_name`, `last_name`, `email`, `city` (a city ID, or `null` to clear it), `email_weather_updates` and `preferred_units` (`C` or `F`). `username` and `is_verified` are read-only. The response also includes `city_detail` with the city's ID, name and country.

**Changing the email address** marks the account as unverified, revokes all of the user's refresh tokens (they must log in again; access tokens already issued stay valid until they expire) and sends a verification link to the new address. Weather alerts are paused until the new address is verified, because the alert task only checks verified accounts.

### Cities (`/api/locations/`)

| Method | Path | Description |
|---|---|---|
| GET | `cities/` | Paginated city list (20 per page); `?search=` matches the start of the city name or the country code, case-insensitively |

### Weather (`/api/weather/`)

| Method | Path | Description |
|---|---|---|
| GET | `current/?city=<id>` | Current weather |
| GET | `forecast/?city=<id>` | Forecast |

`city` is a city ID from the cities list. `units` is optional (`metric` or `imperial`). If it is omitted, the authenticated user's profile preference is used, then metric. The endpoints are public.

### Favorites and alerts (`/api/favorites/`)

All endpoints require authentication and only ever expose the current user's data.

| Method | Path | Description |
|---|---|---|
| GET | `/` | List favorites |
| POST | `/` | Add a favorite (`{"city": <id>}`); maximum 5 per user, no duplicates |
| GET | `<id>/` | Favorite detail with current weather (`current_weather` is `null` if the provider fails or the weather quota is used up) |
| DELETE | `<id>/` | Remove a favorite |
| GET | `alerts/` | List alerts; filter with `?is_read=true\|false`, display units with `?units=` |
| POST | `alerts/<id>/read/` | Mark one alert as read |
| POST | `alerts/read-all/` | Mark all alerts as read |

### Errors

Provider failures are translated into generic responses: **504** for a timeout, **503** (with `Retry-After`) when the provider is unavailable or rate limited, and **502** for anything else (such as a rejected API key or a malformed response). Dictionary error bodies include a `status_code` field.

## Caching

- Django's Redis cache backend stores normalized weather per city under keys like `weather:current:city:<id>:v1`.
- Default TTLs: 30 minutes for current weather and 60 minutes for forecasts (`WEATHER_CURRENT_CACHE_TTL`, `WEATHER_FORECAST_CACHE_TTL`, in seconds).
- Cached payloads are always metric. Conversion to imperial happens when the response is built, so one cache entry serves both unit systems.
- The throttle counters use the same Redis cache, so limits are shared across processes.

## Throttling

| Scope | Limit | Keyed by |
|---|---|---|
| Weather, anonymous | 60/minute | IP |
| Weather, authenticated | 120/minute | User |
| Favorites create and delete | 100/minute | User |
| Sign-up | 5/hour | IP |
| Login | 10/minute and 5/minute | IP; IP + submitted email or username |
| Password reset request | 5/hour and 5/hour | IP; IP + email |
| Password reset confirm | 10/hour | IP |
| Email-verification request | 3/hour and 3/hour | User; IP |
| Email-verification confirm | 10/hour | IP |
| Password change | 10/hour and 5/hour | IP; User |

Weather and favorites limits are configured in `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]`. Account limits are defined on the classes in `accounts/throttles.py`.

**Behind a reverse proxy:** by default the throttles use the socket address and ignore `X-Forwarded-For`, because that header is client-controlled. If you run behind a proxy, set `IPWARE_TRUSTED_PROXY_IPS` to its address (comma-separated IPs or CIDRs). Without it, every user behind the proxy shares one limit.

## Weather Alerts

A Celery Beat schedule runs `favorites.tasks.check_favorite_city_alerts` every 15 minutes.

- It only checks favorites of users with a verified email (`is_verified`).
- Weather is fetched once per unique city, using the cache, so a reading can be up to one current-weather TTL old.
- A **cold** alert triggers at 0 °C or below and a **heat** alert at 30 °C or above (`WEATHER_ALERT_FREEZING_C`, `WEATHER_ALERT_HEAT_C` in settings).
- The same alert type is not repeated for the same favorite within 12 hours.
- An email is sent only if the user's profile has `email_weather_updates` enabled. Without it, the alert is still created and appears in `alerts/`.
- If every city lookup fails, the task retries up to 3 times, 60 seconds apart.

In development, emails are printed to the console of the backend and worker containers. Set `EMAIL_BACKEND` and the related Django email settings for real delivery.

## Configuration

| Variable | Required | Description |
|---|---|---|
| `SECRET_KEY` | Yes | Django secret key |
| `DEBUG` | Yes | `True` or `False` |
| `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_ROOT_PASSWORD` | Yes | Database settings, shared by the `db` and `backend` containers |
| `MYSQL_HOST`, `MYSQL_PORT` | No | Default `db` and `3306` |
| `OPENWEATHER_API_KEY` | Yes for weather | Without it, weather requests return a 502 |
| `WEATHER_CURRENT_CACHE_TTL`, `WEATHER_FORECAST_CACHE_TTL` | No | Seconds; defaults 1800 and 3600 |
| `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | No | Set by Docker Compose; set them yourself only when running outside Docker |
| `EMAIL_BACKEND`, `DEFAULT_FROM_EMAIL` | No | Default: console backend and `noreply@example.com` |
| `IPWARE_TRUSTED_PROXY_IPS` | No | Trusted reverse-proxy IPs or CIDRs |

Profiles are created automatically for new users. They hold the home city, preferred temperature unit and the email-alert switch, and can be edited through `/api/accounts/profile/` or the Django admin.

## Development

Run the tests and the linter inside the backend container:

```bash
docker compose exec backend python manage.py test
docker compose exec backend flake8
```

Tests cover each app: the OpenWeatherMap client (with JSON fixtures), normalizers, services and caching, serializers and unit conversion, the exception handler, throttles, account flows, favorites permissions and alerts. They do not call the real provider. Django creates a separate test database, so the MySQL user needs privileges on `test_<MYSQL_DATABASE>`; if the run fails with an access-denied error, grant them or run with a more privileged user. Code style is checked with flake8 (88 columns) and formatted with black.

## Known Limitations

- **Development setup only.** Compose runs Django's development server. Before any public deployment, use a production application server and set `DEBUG=False`, `ALLOWED_HOSTS` and HTTPS-related settings.
- **Redis is exposed on the host (port 6379).** `docker-compose.yml` publishes it for local debugging, and this Redis has no password. Anyone who can reach that port can read and modify the cache and the Celery queue. In production, remove the `ports` entry of the `redis` service; the other containers still reach it at `redis:6379` over the Compose network. For local debugging only, bind it to the loopback interface instead (`"127.0.0.1:6379:6379"`). MySQL is not published to the host.
- **Email links point at the API.** Password-reset and verification emails link to backend URLs. The verification link works from a browser. The reset link only confirms (via GET) that the token is valid and explains the request to send; the new password must still be submitted with a POST, so a frontend page is needed for a complete flow.
- **No CORS configuration.** A browser frontend on another origin cannot call the API until CORS headers are added.
- **No frontend yet.** The React application is not part of this repository.
- **The Dockerfile uses Tsinghua University mirrors** for both pip (`PIP_INDEX_URL`) and Debian packages (the `sed` command that rewrites `/etc/apt/sources.list.d/debian.sources`). They suit some networks but may be slow, blocked or unwanted elsewhere. To use the default sources, remove the `PIP_INDEX_URL` line and the `sed` command from the `Dockerfile`, then rebuild with `docker compose build --no-cache`. Also consider whether you want to trust a third-party mirror for your build.

## License

Apache License 2.0. See [LICENSE](LICENSE).
