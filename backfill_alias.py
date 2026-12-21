import os
import uuid
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from core.models import Room

missing = Room.objects.filter(qr_alias__isnull=True) | Room.objects.filter(qr_alias="")
count = 0

for r in missing:
    r.qr_alias = f"q-{uuid.uuid4().hex[:10]}"
    r.save(update_fields=["qr_alias"])
    count += 1

print(f"Backfilled {count} rooms.")
for r in Room.objects.all()[:5]:
    print(r.room_number, "|", r.qr_alias, "|", r.qr_token)
    