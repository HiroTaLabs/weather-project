from rest_framework import serializers
from locations.models import City
from .models import FavoriteCity


class FavoriteCitySerializers(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(
        view_name="favorite-city-detail",
    )
    city = serializers.PrimaryKeyRelatedField(queryset=City.objects.all())
    city_name = serializers.CharField(source="city.name", read_only=True)
    country = serializers.CharField(source="city.country", read_only=True)

    class Meta:
        model = FavoriteCity
        fields = ["url", "id", "city", "city_name", "country", "created_at"]
        read_only_fields = ["url", "id", "city_name", "country", "created_at"]

    def validate(self, attrs):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        city = attrs.get("city")

        if user and user.is_authenticated and city is not None:
            if FavoriteCity.objects.filter(user=user, city=city).exists():
                raise serializers.ValidationError(
                    {"city": "This city is already in your favorites honey."}
                )

            current_count = FavoriteCity.objects.filter(user=user).count()
            if current_count >= FavoriteCity.MAX_FAVORITES_PER_USER:
                raise serializers.ValidationError(
                    f"You can save at most\
                    {FavoriteCity.MAX_FAVORITES_PER_USER} favorite cities darling."
                )

        return attrs

    def create(self, validated_data):
        user = self.context["request"].user
        return FavoriteCity.objects.create(user=user, **validated_data)
