"""Tests for the public, searchable city-list endpoint."""

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from locations.models import City


class CityListViewTests(TestCase):
    """Verify city-list access, pagination, ordering, search, and field exposure."""

    def setUp(self):
        """Create more than one page of cities with duplicate and varied names."""
        super().setUp()
        self.client = APIClient()
        names = ["Beta", "Alpha", "Alpha"] + [
            f"City {index:02d}" for index in range(22)
        ]
        self.cities = []
        for index, name in enumerate(names, start=1):
            city = City.objects.create(
                geoname_id=100000 + index,
                name=name,
                country="IR",
                lat=30.0 + index,
                lon=50.0 + index,
            )
            self.cities.append(city)
        self.url = reverse("Cities")

    def test_anonymous_list_is_paginated_and_ordered(self):
        """Allow anonymous users and return the first 20 cities in stable order."""
        expected = sorted(self.cities, key=lambda city: (city.name, city.pk))

        with self.assertNumQueries(2):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["count"], 25)
        self.assertIsNone(payload["previous"])
        self.assertIsNotNone(payload["next"])
        self.assertEqual(len(payload["results"]), 20)
        self.assertEqual(
            [(item["name"], item["id"]) for item in payload["results"]],
            [(city.name, city.pk) for city in expected[:20]],
        )

    def test_second_page_contains_remaining_cities(self):
        """Return the remaining five entries when requesting page two."""
        expected = sorted(self.cities, key=lambda city: (city.name, city.pk))
        response = self.client.get(self.url, {"page": 2})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(len(payload["results"]), 5)
        self.assertIsNotNone(payload["previous"])
        self.assertIsNone(payload["next"])
        self.assertEqual(
            [(item["name"], item["id"]) for item in payload["results"]],
            [(city.name, city.pk) for city in expected[20:]],
        )

    def test_search_matches_name_prefix_case_insensitively(self):
        """Match city-name prefixes without regard to letter case."""
        City.objects.create(
            geoname_id=200001,
            name="Tehran Central",
            country="IR",
            lat=35.7,
            lon=51.4,
        )
        City.objects.create(
            geoname_id=200002,
            name="Mashhad",
            country="IR",
            lat=36.3,
            lon=59.6,
        )

        response = self.client.get(self.url, {"search": "tEh"})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["count"], 1)
        self.assertEqual(
            [item["name"] for item in payload["results"]],
            ["Tehran Central"],
        )

    def test_search_without_matches_returns_empty_page(self):
        """Return an empty result page when no city name has the requested prefix."""
        response = self.client.get(self.url, {"search": "not-a-city"})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["count"], 0)
        self.assertEqual(payload["results"], [])

    def test_geoname_id_is_not_exposed(self):
        """Expose public city fields but omit the provider's geoname identifier."""
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        city_data = response.json()["results"][0]
        self.assertEqual(
            set(city_data),
            {"id", "name", "country", "lat", "lon"},
        )
        self.assertNotIn("geoname_id", city_data)
