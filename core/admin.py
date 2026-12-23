from django.contrib import admin
from .models import Hotel, Room, StaySession, MenuItem, Category, Payment

admin.site.register([Category, Payment])


@admin.register(Hotel)
class HotelAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "currency_symbol")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("room_number", "hotel", "qr_token", "is_active")
    list_filter = ("hotel",)
    readonly_fields = ("qr_token",)


@admin.register(StaySession)
class StaySessionAdmin(admin.ModelAdmin):
    list_display = ("guest_name", "room", "status", "total_billed", "checked_in_at")
    list_filter = ("status", "hotel")


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "price", "hotel", "is_available")
    list_filter = ("hotel", "category", "is_available")