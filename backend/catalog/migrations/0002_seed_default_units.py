from typing import Any

from django.db import migrations

DEFAULT_UNIT_NAMES = ("dona", "kg", "litr", "metr", "quti")


def seed_missing_default_units(apps: Any, schema_editor: Any) -> None:
    """Backfill the seeded units for shops created before seeding existed."""
    Shop = apps.get_model("shops", "Shop")
    Unit = apps.get_model("catalog", "Unit")
    for shop in Shop.objects.all().iterator():
        existing = {
            name.lower()
            for name in Unit.objects.filter(shop_id=shop.id).values_list("name", flat=True)
        }
        for name in DEFAULT_UNIT_NAMES:
            if name not in existing:
                Unit.objects.create(shop_id=shop.id, name=name, is_default=True)


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0001_initial"),
        ("shops", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_missing_default_units, migrations.RunPython.noop),
    ]
