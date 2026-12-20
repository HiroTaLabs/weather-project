from datetime import timedelta
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import IntegrityError, transaction, connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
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


@override_settings(CACHES=LOCMEM_CACHE)
class FavoriteCityAdminTests(TestCase):

    def setUp(self):
        cache.clear()
        self.superuser = User.objects.create_superuser(
            email="admin@example.com",
            username="admin",
            password="AdminPassword123!",
        )
        self.staff_no_perm = User.objects.create_user(
            email="staff@example.com",
            username="staff",
            password="StaffPassword123!",
            is_staff=True,
        )
        self.regular_user = User.objects.create_user(
            email="alice@example.com",
            username="alice",
            password="UserPassword123!",
        )
        self.cities = create_cities(5, start_geoname_id=200000)
        self.favorite = FavoriteCity.objects.create(
            user=self.regular_user,
            city=self.cities[0],
        )

        self.changelist_url = reverse("admin:favorites_favoritecity_changelist")
        self.add_url = reverse("admin:favorites_favoritecity_add")
        self.change_url = reverse(
            "admin:favorites_favoritecity_change", args=[self.favorite.pk]
        )

    def tearDown(self):
        cache.clear()

    def test_favorite_city_is_registered_in_admin(self):
        self.assertIn(FavoriteCity, admin.site._registry)

    def test_superuser_can_access_changelist_add_and_change(self):
        self.client.force_login(self.superuser)

        for url in (self.changelist_url, self.add_url, self.change_url):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)

    def test_non_staff_redirected_and_staff_without_perm_gets_403(self):
        self.client.force_login(self.regular_user)
        response = self.client.get(self.changelist_url)
        self.assertRedirects(
            response,
            f"{reverse('admin:login')}?next={self.changelist_url}",
            fetch_redirect_response=False,
        )

        self.client.force_login(self.staff_no_perm)
        response = self.client.get(self.changelist_url)
        self.assertEqual(response.status_code, 403)

    def test_admin_search_fields(self):
        self.client.force_login(self.superuser)
        model_admin = admin.site._registry[FavoriteCity]

        for term, expected_min in (
            ("alice@example.com", 1),
            ("alice", 1),
            ("City 1", 1),
            ("IR", 1),
        ):
            request = self.client.get(self.changelist_url, {"q": term}).wsgi_request
            queryset, _ = model_admin.get_search_results(
                request, FavoriteCity.objects.all(), term
            )
            self.assertGreaterEqual(queryset.count(), expected_min)

        request = self.client.get(
            self.changelist_url,
            {"q": "no-such-match-xyz"}).wsgi_request
        queryset, _ = model_admin.get_search_results(
            request, FavoriteCity.objects.all(), "no-such-match-xyz"
        )
        self.assertEqual(queryset.count(), 0)

    def test_country_list_filter(self):
        self.client.force_login(self.superuser)
        response = self.client.get(self.changelist_url, {"city__country": "IR"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.cities[0].name)

    def test_created_at_is_readonly_on_change_page(self):
        self.client.force_login(self.superuser)
        model_admin = admin.site._registry[FavoriteCity]
        request = self.client.get(self.change_url).wsgi_request
        readonly_fields = model_admin.get_readonly_fields(request, self.favorite)
        self.assertIn("created_at", readonly_fields)

    def test_changelist_query_count_is_constant_for_1_and_5_rows(self):
        self.client.force_login(self.superuser)

        with CaptureQueriesContext(connection) as one_row_ctx:
            response_1 = self.client.get(self.changelist_url)
        self.assertEqual(response_1.status_code, 200)

        for city in self.cities[1:5]:
            FavoriteCity.objects.create(user=self.regular_user, city=city)

        with CaptureQueriesContext(connection) as five_rows_ctx:
            response_5 = self.client.get(self.changelist_url)
        self.assertEqual(response_5.status_code, 200)

        self.assertEqual(
            len(one_row_ctx.captured_queries),
            len(five_rows_ctx.captured_queries)
        )

    def _changelist_query_budget(self):
        # Placeholder upper bound overridden by dynamic comparison in test above;
        # use assertNumQueries with a single captured baseline if preferred.
        return len(self._capture_queries())

    def _capture_queries(self):
        with self.captureOnCommitCallbacks(execute=True):
            pass
        # Simpler: measure 1-row count first without nested assertNumQueries
        with self.assertNumQueries(None) if False else self.assertRaises(
            AssertionError
        ):
            pass
        return 0
