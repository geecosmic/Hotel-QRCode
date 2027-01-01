import uuid
from decimal import Decimal
from django.db import models
from core.models import Hotel, Room, StaySession


class ServiceRequest(models.Model):
    STATUS_CHOICES = [
    ("pending", "Pending"),
    ("in_progress", "In Progress"),
    ("ready", "Ready for Delivery"),
    ("delivered", "Delivered"),
    ("completed", "Completed"),   # keep for backwards compat / quick-complete
    ("cancelled", "Cancelled"),
]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name="requests")
    room = models.ForeignKey(Room, on_delete=models.SET_NULL, null=True)
    stay_session = models.ForeignKey(StaySession, on_delete=models.CASCADE, related_name="requests")
    items = models.JSONField(default=list)   # [{"id": "...", "name": "Star", "qty": 2, "price": "1500.00"}]
    special_instructions = models.TextField(blank=True)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    cancel_reason = models.CharField(max_length=200, blank=True)
    cancelled_at = models.DateTimeField(blank=True, null=True)
    order_number = models.CharField(max_length=20, blank=True)   # e.g. "ORD-0001"
    handled_by = models.ForeignKey("auth.User",on_delete=models.SET_NULL,null=True,blank=True,related_name="handled_requests",)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        room_no = self.room.room_number if self.room else "?"
        return f"Room {room_no} - {self.get_status_display()} ({self.total_amount})"

    def recalculate_total_from_items(self):
        total = sum(
            Decimal(str(i.get("price", 0))) * int(i.get("qty", 1))
            for i in self.items
        )
        self.total_amount = total
        self.save(update_fields=["total_amount"])
        


class OrderCounter(models.Model):
    """One row per hotel — tracks the next order number to issue."""
    hotel = models.OneToOneField(
        Hotel, on_delete=models.CASCADE, related_name="order_counter"
    )
    last_number = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.hotel.name}: last ORD-{self.last_number:04d}" 
    
    
def generate_order_number(hotel):
    """
    Atomically increment the hotel's counter and return the next order number.
    Uses select_for_update to prevent duplicates under concurrent order creation.
    """
    from django.db import transaction

    with transaction.atomic():
        counter, _ = OrderCounter.objects.select_for_update().get_or_create(
            hotel=hotel, defaults={"last_number": 0}
        )
        counter.last_number += 1
        counter.save(update_fields=["last_number"])
        return f"ORD-{counter.last_number:04d}"           
    
    
    
    
class OrderAudit(models.Model):
    """A record of every cancellation, removed item and void."""
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name="order_audits",
                              editable=False)
    order = models.ForeignKey(ServiceRequest, on_delete=models.CASCADE, related_name="audits")
    action = models.CharField(max_length=20)
    detail = models.CharField(max_length=200, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    reason = models.CharField(max_length=200, blank=True)
    user = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        self.hotel_id = self.order.hotel_id
        super().save(*args, **kwargs)


class Complaint(models.Model):
    CATEGORIES = [("room", "Room"), ("service", "Staff or service"), ("food", "Food or drinks"),
                  ("bill", "Bill"), ("noise", "Noise"), ("other", "Something else")]

    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name="complaints", editable=False)
    stay = models.ForeignKey(StaySession, on_delete=models.CASCADE, related_name="complaints")
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="complaints")
    category = models.CharField(max_length=20, choices=CATEGORIES)
    message = models.TextField(max_length=1000)
    status = models.CharField(max_length=10, default="open",
                              choices=[("open", "Open"), ("resolved", "Resolved")])
    action_taken = models.CharField(max_length=300, blank=True)
    hidden_by_guest = models.BooleanField(default=False)
    resolved_by = models.ForeignKey("auth.User", null=True, blank=True, on_delete=models.SET_NULL)
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        self.hotel_id = self.stay.hotel_id
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Room {self.room.room_number}: {self.get_category_display()}"
