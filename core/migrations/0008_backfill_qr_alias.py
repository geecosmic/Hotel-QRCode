import uuid
from django.db import migrations


def backfill(apps, schema_editor):
    Room = apps.get_model("core", "Room")
    seen = set()
    for room in Room.objects.all():
        # Keep existing aliases (they are printed on QR cards); fill blanks and duplicates.
        if not room.qr_alias or room.qr_alias in seen:
            room.qr_alias = f"q-{uuid.uuid4().hex[:10]}"
            room.save(update_fields=["qr_alias"])
        seen.add(room.qr_alias)


class Migration(migrations.Migration):
    dependencies = [("core", "0007_payment")]
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
