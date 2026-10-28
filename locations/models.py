from django.db import models


class City(models.Model):
    geoname_id = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=200, db_index=True)
    country = models.CharField(max_length=2)
    lat = models.FloatField()
    lon = models.FloatField()

    def __str__(self):
        return self.name
