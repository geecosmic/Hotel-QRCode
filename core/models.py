import uuid
from django.db import models
from django.utils.crypto import get_random_string
from django.core.validators import MinValueValidator, RegexValidator
from django.utils import timezone
from .taxes import StayTaxes, TaxRates

def generate_room_token():
    return f"rm-{get_random_string(10).lower()}"


def hotel_logo_path(hotel, filename):
    return f"hotels/{hotel.slug}/logo/{filename}"


class Hotel(TaxRates):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=150)
    slug = models.SlugField(
        unique=True, help_text="Used in the hotel URL path, e.g. /eko/",
        validators=[RegexValidator(r"^(?!(www|admin|static|media|q|login|logout)$)[a-z0-9]([a-z0-9-]*[a-z0-9])?$",
                                   "Use lowercase letters, numbers and hyphens.")])
    whatsapp_number = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    
    CHIME_CHOICES = [
            ("chime.mp3", "Classic"),
            ("chime2.mp3", "Bell"),
            ("chime3.mp3", "Ding"),
        ]
    chime = models.CharField(max_length=50, choices=CHIME_CHOICES, default="chime.mp3")
    
    logo = models.ImageField(upload_to=hotel_logo_path, blank=True, null=True)
    wifi_ssid = models.CharField(max_length=100, blank=True)
    wifi_password = models.CharField(max_length=100, blank=True)
    currency_symbol = models.CharField(max_length=5, default="₦")
    primary_color = models.CharField(max_length=7, default="#000000")

    def __str__(self):
        return self.name
    
    

def generate_room_alias():
    # Uses uuid — unique across the DB, so Django can backfill existing rows
    # without needing the manual 3-step migration.
    return f"q-{uuid.uuid4().hex[:10]}"

class Room(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name="rooms")
    room_number = models.CharField(max_length=20)
    floor = models.CharField(max_length=20, blank=True)

    qr_token = models.CharField(max_length=32, unique=True, default=generate_room_token)
    qr_alias = models.CharField(max_length=40, unique=True, null=True, blank=True, default=generate_room_alias)
    is_active = models.BooleanField(default=True)
    
    STATUS_CHOICES = [
        ("available", "Available"),
        ("cleaning", "Cleaning"),
        ("maintenance", "Under maintenance"),
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="available")
    status_note = models.CharField(max_length=120, blank=True)

    class Meta:
        unique_together = ("hotel", "room_number")
        ordering = ["room_number"]

    def __str__(self):
        return f"{self.hotel.name} - Room {self.room_number}"

    @property
    def active_stay(self):
        return self.stay_sessions.filter(status="active").first()


class StaySession(StayTaxes):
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
        registration = getattr(self, "registration", None)
        if registration:
            total += registration.room_charge
            
        # self.total_billed = total
        total = self.add_taxes(total)
        self.total_billed = total
        self.save(update_fields=["total_billed"])
        
    @property
    def total_paid(self):
        return self.payments.aggregate(models.Sum("amount"))["amount__sum"] or 0

    @property
    def balance_due(self):
        return self.total_billed - self.total_paid    

    def __str__(self):
        return f"Room {self.room.room_number} - {self.guest_name}"

class Payment(models.Model):
    METHOD_CHOICES = [
        ("cash", "Cash"),
        ("pos", "POS"),
        ("transfer", "Bank Transfer"),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name="payments",
                              editable=False)
    stay_session = models.ForeignKey(
        StaySession, on_delete=models.CASCADE, related_name="payments"
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=20, choices=METHOD_CHOICES, default="cash")
    note = models.CharField(max_length=200, blank=True)
    recorded_by = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        self.hotel_id = self.stay_session.hotel_id
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.stay_session.guest_name} - {self.amount} ({self.get_method_display()})"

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
    
    
class Category(models.Model):
    SECTION_CHOICES = [
        ("food", "Food"),
        ("drinks", "Drinks"),
        ("services", "Room Requests"),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name="categories")
    name = models.CharField(max_length=50)
    section = models.CharField(max_length=10, choices=SECTION_CHOICES, default="food")
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        unique_together = ("hotel", "name")

    def __str__(self):
        return f"{self.name} ({self.section})"    
    
    
    
class GuestRegistration(models.Model):
    """Full lodging details. Stays from quick check-in have none."""
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name="registrations",
                              editable=False)
    stay = models.OneToOneField(StaySession, on_delete=models.CASCADE, related_name="registration")

    title = models.CharField(max_length=10, blank=True)
    first_name = models.CharField(max_length=60)
    last_name = models.CharField(max_length=60)
    gender = models.CharField(max_length=10, blank=True, choices=[("Female", "Female"), ("Male", "Male")])
    date_of_birth = models.DateField(blank=True, null=True)
    nationality = models.CharField(max_length=60, default="Nigerian")

    phone = models.CharField(max_length=30)
    email = models.EmailField(blank=True)
    address = models.TextField("Home address")

    id_type = models.CharField("ID type", max_length=30, choices=[
        ("National ID", "National ID"), ("Passport", "Passport"),
        ("Driver's licence", "Driver's licence"), ("Voter's card", "Voter's card")])
    id_number = models.CharField("ID number", max_length=50)

    expected_departure = models.DateField(blank=True, null=True)
    adults = models.PositiveSmallIntegerField(default=1)
    children = models.PositiveSmallIntegerField(default=0)
    nightly_rate = models.DecimalField("Room rate per night", max_digits=8, decimal_places=2,
                                       validators=[MinValueValidator(0)])
    purpose_of_visit = models.CharField(max_length=100, blank=True)
    arriving_from = models.CharField(max_length=100, blank=True)
    going_to = models.CharField(max_length=100, blank=True)

    next_of_kin_name = models.CharField(max_length=120, blank=True)
    next_of_kin_phone = models.CharField(max_length=30, blank=True)

    company = models.CharField(max_length=100, blank=True)
    vehicle_plate = models.CharField(max_length=20, blank=True)
    notes = models.TextField(blank=True)

    nights_billed = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        self.hotel_id = self.stay.hotel_id
        super().save(*args, **kwargs)

    @property
    def nights(self):
        end = self.stay.checked_out_at or timezone.now()
        days = (timezone.localdate(end) - timezone.localdate(self.stay.checked_in_at)).days
        return max(days, 1)

    @property
    def room_charge(self):
        return self.nightly_rate * self.nights


class StaffProfile(models.Model):
    """Links a staff account to one hotel. Superusers have none."""
    user = models.OneToOneField("auth.User", on_delete=models.CASCADE, related_name="staff_profile")
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name="staff")
    is_manager = models.BooleanField(default=False, help_text="Settings, reports, staff and voids")

    def __str__(self):
        return f"{self.user.username} ({self.hotel.name})"
