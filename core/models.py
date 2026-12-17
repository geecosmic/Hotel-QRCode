import uuid
from django.db import models
from django.utils.crypto import get_random_string


def generate_room_token():
    return f"rm-{get_random_string(10).lower()}"


class Hotel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=150)
    slug = models.SlugField(unique=True)
    wifi_ssid = models.CharField(max_length=100, blank=True)
    wifi_password = models.CharField(max_length=100, blank=True)
    currency_symbol = models.CharField(max_length=5, default="₦")
    primary_color = models.CharField(max_length=7, default="#0F172A")

    def __str__(self):
        return self.name


class Room(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name="rooms")
    room_number = models.CharField(max_length=20)
    floor = models.CharField(max_length=20, blank=True)
    qr_token = models.CharField(max_length=32, unique=True, default=generate_room_token)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ("hotel", "room_number")
        ordering = ["room_number"]

    def __str__(self):
        return f"{self.hotel.name} - Room {self.room_number}"

    @property
    def active_stay(self):
        return self.stay_sessions.filter(status="active").first()


class StaySession(models.Model):
    STATUS_CHOICES = [("active", "Active"), ("checked_out", "Checked Out")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name="stay_sessions")
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="stay_sessions")
    guest_name = models.CharField(max_length=150)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")
    total_billed = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    checked_in_at = models.DateTimeField(auto_now_add=True)
    checked_out_at = models.DateTimeField(blank=True, null=True)

    def recalculate_total(self):
        total = (
            self.requests.exclude(status="cancelled")
            .aggregate(models.Sum("total_amount"))["total_amount__sum"]
            or 0
        )
        self.total_billed = total
        self.save(update_fields=["total_billed"])

    def __str__(self):
        return f"Room {self.room.room_number} - {self.guest_name}"


class MenuItem(models.Model):
    SECTION_CHOICES = [
    ("food", "Food"),
    ("drinks", "Drinks"),
    ("services", "Room Requests"),
]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name="menu_items")
    category = models.CharField(max_length=50) 
    section = models.CharField(max_length=10,choices=SECTION_CHOICES,default="food",)# Food, Beer, Wine, Soft Drink
    name = models.CharField(max_length=120)          # Star, Goldberg, Bachus, Jollof Rice
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    is_available = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "name"]

    def __str__(self):
        return f"{self.name} ({self.price})"