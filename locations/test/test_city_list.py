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
