from django.db import migrations, models


class Migration(migrations.Migration):
    """Add the location of each station (ADR 0023).

    Rows that already exist get a one-off placeholder: the entrypoint runs import_stations right
    after migrate, and it replaces every row with its real location.
    """

    dependencies = [
        ("stations", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="station",
            name="latitude",
            field=models.FloatField(default=39.8),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="station",
            name="longitude",
            field=models.FloatField(default=-98.6),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="station",
            name="location_precision",
            field=models.CharField(
                choices=[
                    ("exit", "exit"),
                    ("intersection", "intersection"),
                    ("city", "city"),
                ],
                default="city",
                max_length=12,
            ),
            preserve_default=False,
        ),
        migrations.AddConstraint(
            model_name="station",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("latitude__range", (24, 50)), ("longitude__range", (-125, -66))
                ),
                name="station_in_contiguous_us",
            ),
        ),
        migrations.AddConstraint(
            model_name="station",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("location_precision__in", ["exit", "intersection", "city"])
                ),
                name="station_location_precision_known",
            ),
        ),
    ]
