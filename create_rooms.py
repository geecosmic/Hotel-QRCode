import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from core.models import Hotel, Room

# ==========================================================
# CONFIGURATION — edit these values
# ==========================================================
START_FLOOR = 1        # First floor number
END_FLOOR = 5          # Last floor number (inclusive)
ROOMS_PER_FLOOR = 5    # Number of rooms per floor
# ==========================================================


def create_rooms():
    hotel = Hotel.objects.first()
    if not hotel:
        print("No hotel found. Create a hotel first in /reception/settings/ or /admin/.")
        return

    print(f"Hotel: {hotel.name} (slug: {hotel.slug})")

    created = 0
    skipped = 0

    for floor in range(START_FLOOR, END_FLOOR + 1):
        for room_num in range(1, ROOMS_PER_FLOOR + 1):
            room_number = f"{floor}{room_num:02d}"
            floor_label = f"Floor {floor}"

            obj, was_created = Room.objects.get_or_create(
                hotel=hotel,
                room_number=room_number,
                defaults={
                    "floor": floor_label,
                    "is_active": True,
                },
            )

            if was_created:
                created += 1
                print(f"  Created Room {room_number} ({floor_label})")
            else:
                skipped += 1

    print("\n=== Done ===")
    print(f"Created: {created}")
    print(f"Skipped (already existed): {skipped}")
    print(f"Total rooms: {Room.objects.filter(hotel=hotel).count()}")


if __name__ == "__main__":
    create_rooms()