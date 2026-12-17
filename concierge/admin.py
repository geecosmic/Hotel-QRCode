from django.contrib import admin
from .models import ServiceRequest


@admin.register(ServiceRequest)
class ServiceRequestAdmin(admin.ModelAdmin):
    list_display = ("room", "stay_session", "total_amount", "status", "created_at")
    list_filter = ("status",)