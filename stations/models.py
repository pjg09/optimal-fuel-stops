from django.db import models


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

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gt=0), name="station_price_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.city}, {self.state})"
