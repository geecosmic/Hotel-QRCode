from django.contrib import admin
from django.urls import path

from .models import (Category, GuestRegistration, Hotel, MenuItem, Payment, Room,
                     StaffProfile, StaySession)
from .onboarding import onboard_view
from .tenant_admin import TenantAdmin


@admin.register(Hotel)
class HotelAdmin(admin.ModelAdmin):
    """Django gives hotel staff no permission here unless a superuser grants it."""
    list_display = ("name", "slug", "is_active", "currency_symbol", "created_at")
    list_filter = ("is_active",)
    prepopulated_fields = {"slug": ("name",)}

    def get_urls(self):
        return [path("onboard/", self.admin_site.admin_view(
            lambda request: onboard_view(request, self.admin_site)), name="onboard_hotel")] + super().get_urls()

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    has_add_permission = has_module_permission
    has_change_permission = has_delete_permission = has_view_permission


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "hotel", "is_manager")
    list_filter = ("hotel",)

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    has_add_permission = has_module_permission
    has_change_permission = has_delete_permission = has_view_permission


@admin.register(Room)
class RoomAdmin(TenantAdmin):
    list_display = ("room_number", "hotel", "qr_token", "is_active")
    list_filter = ("hotel",)
    readonly_fields = ("qr_token",)


@admin.register(StaySession)
class StaySessionAdmin(TenantAdmin):
    list_display = ("guest_name", "room", "status", "total_billed", "checked_in_at")
    list_filter = ("status", "hotel")


@admin.register(MenuItem)
class MenuItemAdmin(TenantAdmin):
    list_display = ("name", "category", "price", "hotel", "is_available")
    list_filter = ("hotel", "category", "is_available")


@admin.register(Category)
class CategoryAdmin(TenantAdmin):
    list_display = ("name", "section", "hotel", "sort_order")
    list_filter = ("hotel",)


@admin.register(Payment)
class PaymentAdmin(TenantAdmin):
    list_display = ("stay_session", "amount", "method", "created_at", "hotel")
    list_filter = ("hotel",)


@admin.register(GuestRegistration)
class GuestRegistrationAdmin(TenantAdmin):
    list_display = ["first_name", "last_name", "phone", "stay", "created_at"]
    search_fields = ["first_name", "last_name", "phone", "id_number"]
    readonly_fields = ["stay", "nights_billed", "created_by", "created_at"]

    def has_add_permission(self, request):
        return False  # register guests from Reception, so a stay is created
