# Weather API

A weather-service backend built with Django and Django REST Framework (DRF). The project is being developed as a learning-focused foundation for a React weather application, with an emphasis on clean API design and scalable integrations.

## Project Goals

- Act as a backend proxy between the React frontend and an external weather provider, such as OpenWeatherMap.
- Normalize provider responses into a stable, frontend-friendly JSON format using DRF serializers and validation.
- Cache weather data with Redis to reduce duplicate requests and stay within external API rate limits; use DRF throttling to protect the backend.
- Support user accounts with JWT authentication, personal favorite cities, and permissions that restrict users to their own data.
- Add configurable weather alerts and asynchronous email or notification delivery with Celery.

> **Development status:** These are project goals. Redis caching, JWT authentication, favorites, weather-provider integration, and Celery tasks are not yet configured in the current project setup.

## Current Stack

- Python 3.12
- Django 6.1
- Django REST Framework
- MySQL 8.4
- Docker and Docker Compose

Redis and Celery are planned components and will be added as the project evolves.

## Prerequisites

- Docker Engine
- Docker Compose (the `docker compose` command)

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

## Configuration Notes

- Keep `.env` out of version control. Do not commit production secrets.
- The current Compose setup runs Django's development server; use a production-ready application server and deployment configuration before deploying publicly.
- An external weather API key will be needed when provider integration is implemented.

## Roadmap

1. Integrate an external weather provider and define normalized weather response serializers.
2. Add Redis-backed caching and API throttling.
3. Implement JWT authentication, user-owned favorite cities, and object-level permissions.
4. Add user-configurable weather alerts and asynchronous delivery with Celery.
