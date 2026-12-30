"""Admin base class: hotel staff see and edit only their own hotel's records."""
from django.contrib import admin

from .tenancy import user_hotel


class TenantAdmin(admin.ModelAdmin):
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        return qs.filter(hotel=user_hotel(request.user))  # no profile: nothing

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if not request.user.is_superuser:
            hotel = user_hotel(request.user)
            model = db_field.related_model
            if model._meta.label == "auth.User":
                kwargs["queryset"] = model.objects.filter(staff_profile__hotel=hotel)
            elif any(f.name == "hotel" for f in model._meta.fields):
                kwargs["queryset"] = model.objects.filter(hotel=hotel)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_exclude(self, request, obj=None):
        exclude = list(super().get_exclude(request, obj) or [])
        if not request.user.is_superuser:
            exclude.append("hotel")
        return exclude

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        if not request.user.is_superuser:
            fields = [f for f in fields if f != "hotel"]
        return fields

    def get_list_filter(self, request):
        filters = super().get_list_filter(request)
        if not request.user.is_superuser:
            filters = [f for f in filters if f != "hotel"]
        return filters

    def get_list_display(self, request):
        columns = super().get_list_display(request)
        if not request.user.is_superuser:
            columns = [c for c in columns if c != "hotel"]
        return columns

    def save_model(self, request, obj, form, change):
        # Models whose hotel comes from a parent record set it in save()
        if not request.user.is_superuser and obj._meta.get_field("hotel").editable:
            obj.hotel = user_hotel(request.user)
        super().save_model(request, obj, form, change)
