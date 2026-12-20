from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.db import transaction, IntegrityError
from django.utils import timezone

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

    def test_default_ordering_newest_first_and_tie_breaker_by_id(self):
        older = FavoriteCity.objects.create(user=self.user_a, city=self.cities[0])
        tie_first = FavoriteCity.objects.create(user=self.user_a, city=self.cities[1])
        tie_second = FavoriteCity.objects.create(user=self.user_a, city=self.cities[2])

        same_ts = timezone.now()
        FavoriteCity.objects.filter(pk=older.pk).update(
            created_at=same_ts - timedelta(minutes=10)
        )
        FavoriteCity.objects.filter(pk__in=[tie_first.pk, tie_second.pk]).update(
            created_at=same_ts
        )

        ids = list(
            FavoriteCity.objects.filter(user=self.user_a).values_list("id", flat=True)
        )
        self.assertEqual(ids, [tie_second.id, tie_first.id, older.id])

    def test_created_at_is_auto_set_and_not_editable(self):
        field = FavoriteCity._meta.get_field("created_at")
        self.assertTrue(field.auto_now_add)
        self.assertFalse(field.editable)

        fav = FavoriteCity.objects.create(user=self.user_a, city=self.cities[0])
        self.assertIsNotNone(fav.created_at)

    def test_max_favorites_per_user_constant_is_five(self):
        self.assertEqual(FavoriteCity.MAX_FAVORITES_PER_USER, 5)

    def test_deleting_user_deletes_only_that_users_favorites(self):
        fav_a = FavoriteCity.objects.create(user=self.user_a, city=self.cities[0])
        fav_b = FavoriteCity.objects.create(user=self.user_b, city=self.cities[0])

        self.user_a.delete()

        self.assertFalse(FavoriteCity.objects.filter(pk=fav_a.pk).exists())
        self.assertTrue(FavoriteCity.objects.filter(pk=fav_b.pk).exists())

    def test_deleting_city_deletes_its_favorites(self):
        fav_a = FavoriteCity.objects.create(user=self.user_a, city=self.cities[0])
        fav_b = FavoriteCity.objects.create(user=self.user_b, city=self.cities[0])

        self.cities[0].delete()

        self.assertFalse(FavoriteCity.objects.filter(pk=fav_a.pk).exists())
        self.assertFalse(FavoriteCity.objects.filter(pk=fav_b.pk).exists())

    def test_deleting_favorite_keeps_user_and_city(self):
        fav = FavoriteCity.objects.create(user=self.user_a, city=self.cities[0])
        fav.delete()

        self.assertTrue(User.objects.filter(pk=self.user_a.pk).exists())
        self.assertTrue(City.objects.filter(pk=self.cities[0].pk).exists())
