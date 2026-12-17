import uuid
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
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]