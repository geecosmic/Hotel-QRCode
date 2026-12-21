import uuid
from decimal import Decimal
from django.db import models
from core.models import Hotel, Room, StaySession


class ServiceRequest(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("in_progress", "In Progress"),
        ("completed", "Completed"),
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
    # handled_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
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