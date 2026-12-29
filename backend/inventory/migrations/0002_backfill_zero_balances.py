from typing import Any

from django.db import migrations


def backfill_zero_balances(apps: Any, schema_editor: Any) -> None:
    """Give every existing product a zero balance row at its default location."""
    Location = apps.get_model("shops", "Location")
    Product = apps.get_model("catalog", "Product")
    StockBalance = apps.get_model("inventory", "StockBalance")

    default_locations = {
        location.shop_id: location for location in Location.objects.filter(is_default=True)
    }
    for product in Product.objects.all().iterator():
        location = default_locations.get(product.shop_id)
        if location is None:
            continue
        StockBalance.objects.get_or_create(
            shop_id=product.shop_id,
            location_id=location.id,
            product_id=product.id,
        )


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0001_initial"),
        ("catalog", "0001_initial"),
        ("shops", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(backfill_zero_balances, migrations.RunPython.noop),
    ]
