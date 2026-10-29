import urllib.request, zipfile, io, csv
from django.core.management.base import BaseCommand

from locations.models import City

URL = "https://download.geonames.org/export/dump/cities15000.zip"

class Command(BaseCommand):
    help = "Download GeoNames cities and load them into the DB"
    
    def handle(self, *args, **options):
        raw = urllib.request.urlopen(URL).read()

        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            with z.open("cities15000.txt") as f:
                reader = csv.reader(io.TextIOWrapper(f, encoding="utf-8"),
                                    delimiter="\t",
                                    quoting=csv.QUOTE_NONE
                                    )
                batch = []
                
                for row in reader:
                    batch.append(City(
                        geoname_id=int(row[0]), name=row[1],
                        country=row[8], lat=float(row[4]), lon=float(row[5]),
                    ))
                before = City.objects.count()    
                City.objects.bulk_create(batch, batch_size=1000, ignore_conflicts=True)
                after = City.objects.count()
        self.stdout.write(self.style.SUCCESS(f'Processed {len(batch)} cities -- number of tabel we had: {before} - number of tabel we have: {after} '))
    
