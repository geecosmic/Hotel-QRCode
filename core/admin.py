from django.contrib import admin
from .models import Hotel, Room, StaySession, MenuItem, Category, Payment, GuestRegistration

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
    
    
    


@admin.register(GuestRegistration)
class GuestRegistrationAdmin(admin.ModelAdmin):
    list_display = ["first_name", "last_name", "phone", "stay", "created_at"]
    search_fields = ["first_name", "last_name", "phone", "id_number"]
    readonly_fields = ["stay", "nights_billed", "created_by", "created_at"]

    def has_add_permission(self, request):
        return False  # register guests from Reception, so a stay is created 
    