from django.db import migrations, models


def hotel_fk(related):
    return models.ForeignKey("core.hotel", on_delete=models.CASCADE,
                             related_name=related, editable=False)


class Migration(migrations.Migration):
    dependencies = [("core", "0016_multi_tenant"), ("concierge", "0008_backfill_hotels")]
    operations = [
        migrations.AlterField("payment", "hotel", hotel_fk("payments")),
        migrations.AlterField("guestregistration", "hotel", hotel_fk("registrations")),
    ]
