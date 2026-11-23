"""Import populated places from the GeoNames cities15000 dataset."""

import urllib.request
import zipfile
import io
import csv
from django.core.management.base import BaseCommand

from locations.models import City

URL = "https://download.geonames.org/export/dump/cities15000.zip"


class Command(BaseCommand):
    """Download GeoNames city data and add missing cities to the database.

    Existing records are preserved because the import uses
    ``bulk_create(..., ignore_conflicts=True)``.
    """

    help = "Download GeoNames cities and load them into the DB"

    def handle(self, *args, **options):
        """Fetch, parse, and bulk-insert the GeoNames city dataset.

        Reports the number of dataset rows processed and the total city count
        before and after the import.
        """
        raw = urllib.request.urlopen(URL).read()

        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            with z.open("cities15000.txt") as f:
                reader = csv.reader(
                    io.TextIOWrapper(f, encoding="utf-8"),
                    delimiter="\t",
                    quoting=csv.QUOTE_NONE,
                )
                batch = []

                for row in reader:
                    batch.append(
                        City(
                            geoname_id=int(row[0]),
                            name=row[1],
                            country=row[8],
                            lat=float(row[4]),
                            lon=float(row[5]),
                        )
                    )
                before = City.objects.count()
                City.objects.bulk_create(batch, batch_size=1000, ignore_conflicts=True)
                after = City.objects.count()
        self.stdout.write(
            self.style.SUCCESS(
                f"Processed {len(batch)} cities. "
                f"Cities in DB: {before} -> {after} (added {after - before})."
            )
        )
