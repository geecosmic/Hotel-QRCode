import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("concierge", "0008_backfill_hotels")]
    operations = [
        migrations.AlterField("orderaudit", "hotel", models.ForeignKey(
            "core.hotel", on_delete=django.db.models.deletion.CASCADE,
            related_name="order_audits", editable=False)),
    ]
