from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import TestCase
from rest_framework.generics import RetrieveAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.test import APIRequestFactory, APISimpleTestCase, force_authenticate

from favorites.models import FavoriteCity
from favorites.permissions import IsOwner
from favorites.views import FavoriteCityDetailView, FavoriteCityListCreateView
from locations.models import City

User = get_user_model()


class IsOwnerUnitTests(APISimpleTestCase):
    """Unit tests for ``IsOwner.has_object_permission`` without views."""

    def setUp(self):
        self.factory = APIRequestFactory()
        self.permission = IsOwner()

    def test_returns_true_for_owner(self):
        user = SimpleNamespace(id=10, is_authenticated=True)
        obj = SimpleNamespace(user_id=10)
        request = self.factory.get("/")
        request.user = user

        result = self.permission.has_object_permission(request, None, obj)

        self.assertIs(result, True)

    def test_returns_false_for_different_authenticated_user(self):
        user = SimpleNamespace(id=10, is_authenticated=True)
        obj = SimpleNamespace(user_id=20)
        request = self.factory.get("/")
        request.user = user

        result = self.permission.has_object_permission(request, None, obj)

        self.assertIs(result, False)

    def test_returns_false_for_anonymous_user(self):
        obj = SimpleNamespace(user_id=10)
        request = self.factory.get("/")
        request.user = AnonymousUser()

        result = self.permission.has_object_permission(request, None, obj)

        self.assertIs(result, False)

    def test_returns_false_when_user_is_none(self):
        obj = SimpleNamespace(user_id=10)
        request = self.factory.get("/")
        request.user = None

        result = self.permission.has_object_permission(request, None, obj)

        self.assertIs(result, False)

    def test_always_returns_real_bool_across_edge_cases(self):
        request = self.factory.get("/")
        cases = [
            (SimpleNamespace(id=1, is_authenticated=True), SimpleNamespace(user_id=1)),
            (SimpleNamespace(id=1, is_authenticated=True), SimpleNamespace(user_id=2)),
            (SimpleNamespace(id=1, is_authenticated=False), SimpleNamespace(user_id=1)),
            (AnonymousUser(), SimpleNamespace(user_id=1)),
            (None, SimpleNamespace(user_id=1)),
        ]
        for user, obj in cases:
            with self.subTest(user=user, obj_user_id=obj.user_id):
                request.user = user
                result = self.permission.has_object_permission(request, None, obj)
                self.assertIsInstance(result, bool)


class UnfilteredFavoriteDetailView(RetrieveAPIView):
    """Test-only view with an unfiltered queryset to verify defense in depth."""

    queryset = FavoriteCity.objects.all()
    permission_classes = [IsAuthenticated, IsOwner]

    def retrieve(self, request, *args, **kwargs):
        from rest_framework.response import Response

        obj = self.get_object()
        return Response({"id": obj.id})


class FavoritePermissionsDesignTests(TestCase):
    """Design guarantees for ``IsOwner`` and favorites views."""

    def setUp(self):
        self.factory = APIRequestFactory()
        self.user_a = User.objects.create_user(
            email="alice@example.com",
            username="alice",
            password="StrongPassword123!",
        )
        self.user_b = User.objects.create_user(
            email="bob@example.com",
            username="bob",
            password="StrongPassword123!",
        )
        self.city = City.objects.create(
            geoname_id=500001,
            name="Tehran",
            country="IR",
            lat=35.6892,
            lon=51.3890,
        )
        self.fav_b = FavoriteCity.objects.create(user=self.user_b, city=self.city)

    def test_is_owner_does_not_override_has_permission(self):
        self.assertNotIn("has_permission", IsOwner.__dict__)

    def test_favorites_views_include_is_authenticated(self):
        self.assertIn(IsAuthenticated, FavoriteCityListCreateView.permission_classes)
        self.assertIn(IsAuthenticated, FavoriteCityDetailView.permission_classes)
        self.assertIn(IsOwner, FavoriteCityDetailView.permission_classes)

    def test_unfiltered_view_with_is_owner_returns_403_for_other_user(self):
        request = self.factory.get(f"/test-favorites/{self.fav_b.pk}/")
        force_authenticate(request, user=self.user_a)
        view = UnfilteredFavoriteDetailView.as_view()

        response = view(request, pk=self.fav_b.pk)

        self.assertEqual(response.status_code, 403)
