from django.db import models

from stations.geolocation.decisions import Precision


class Station(models.Model):
    """A truck stop from the price list, after the normalization of ADR 0003.

    The table is rebuilt from the committed price list every time the server starts
    (ADR 0022). Nothing else writes to it.
    """

    opis_id = models.PositiveIntegerField(primary_key=True)
    name = models.CharField(max_length=100)
    address = models.CharField(max_length=200)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=2)
    # USD per gallon, stored exactly: the price list has up to 8 decimals.
    price = models.DecimalField(max_digits=10, decimal_places=8)
    # Where the station is, and how that was found out (ADR 0004, ADR 0023).
    latitude = models.FloatField()
    longitude = models.FloatField()
    location_precision = models.CharField(
        max_length=12,
        choices=[(precision.value, precision.value) for precision in Precision],
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gt=0), name="station_price_positive"
            ),
            # A box around the contiguous US: catches swapped or mistyped coordinates.
            models.CheckConstraint(
                condition=models.Q(
                    latitude__range=(24, 50), longitude__range=(-125, -66)
                ),
                name="station_in_contiguous_us",
            ),
            models.CheckConstraint(
                condition=models.Q(location_precision__in=[p.value for p in Precision]),
                name="station_location_precision_known",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.city}, {self.state})"
