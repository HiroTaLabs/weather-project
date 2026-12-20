from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.db import transaction, IntegrityError

from locations.models import City

from favorites.models import FavoriteCity

User = get_user_model()

LOCMEM_CACHE = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "favorites-test-cache",
    }
}


def create_cities(count: int, start_geoname_id: int = 100000) -> list[City]:

    cities = []
    for i in range(count):
        cities.append(
            City.objects.create(
                geoname_id=start_geoname_id + i,
                name=f"city {i + 1}",
                country="IR" if i % 2 == 0 else "DE",
                lat=35.0 + i * 1.0,
                lon=51.0 + i * 1.0,
            )
        )
    return cities


@override_settings(CACHES=LOCMEM_CACHE)
class FavoriteCityModelTests(TestCase):

    def setUp(self):
        super().setUp()
        cache.clear()

        self.user_a = User.objects.create_user(
          username="Alice",
          email="Alice123@example.com",
          password="StrongPassword123!",
        )

        self.user_b = User.objects.create_user(
          username="Dave",
          email="Dave123@example.com",
          password="StrongPassword123!",
        )

        self.cities = create_cities(6)

    def tearDown(self):
        cache.clear()

    def test_str_representation(self):
        fav = self.favorite = FavoriteCity.objects.create(
            user=self.user_a,
            city=self.cities[0],
        )
        self.assertEqual(str(fav), f"{self.user_a.id} -> {self.cities[0].id}")

    def test_related_names(self):
        fav = FavoriteCity.objects.create(user=self.user_a, city=self.cities[0])
        self.assertIn(fav, self.user_a.favorite_cities.all())
        self.assertIn(fav, self.cities[0].favorited_by.all())

    def test_unique_constraint_prevents_duplicate_user_city(self):
        FavoriteCity.objects.create(user=self.user_a, city=self.cities[0])

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                FavoriteCity.objects.create(user=self.user_a, city=self.cities[0])

    def test_same_city_can_be_favorited_by_different_users(self):
        fav_a = FavoriteCity.objects.create(user=self.user_a, city=self.cities[0])
        fav_b = FavoriteCity.objects.create(user=self.user_b, city=self.cities[0])
        self.assertEqual(FavoriteCity.objects.filter(city=self.cities[0]).count(), 2)
        self.assertNotEqual(fav_a.pk, fav_b.pk)

    def test_user_can_save_multiple_distinct_cities(self):
        for city in self.cities[:4]:
            FavoriteCity.objects.create(user=self.user_a, city=city)
        self.assertEqual(self.user_a.favorite_cities.count(), 4)
