from django.contrib import admin

from core.tenant_admin import TenantAdmin

from .models import OrderAudit, ServiceRequest


@admin.register(ServiceRequest)
class ServiceRequestAdmin(TenantAdmin):
    list_display = ("room", "stay_session", "total_amount", "status", "created_at")
    list_filter = ("status",)


@admin.register(OrderAudit)
class OrderAuditAdmin(TenantAdmin):
    """The audit trail is read-only."""
    list_display = ("action", "order", "amount", "user", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    has_delete_permission = has_change_permission
