from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from core.decorators import superuser_required
from core.models import Hotel


@login_required
@superuser_required
@require_POST
def save_tax_settings(request):
    hotel = Hotel.objects.first()
    if hotel is None:
        return redirect("staff_settings")
    fields = ["vat_rate", "consumption_tax_rate", "service_charge_rate"]
    try:
        for name in fields:
            field = Hotel._meta.get_field(name)
            value = field.clean(request.POST.get(name) or "0", hotel)
            if not value.is_finite():
                raise ValidationError("Not a number")
            setattr(hotel, name, value)
    except (ValidationError, ArithmeticError):
        messages.error(request, "Enter each rate as a number from 0 to 50, with up to 2 decimals.")
        return redirect("staff_settings")
    hotel.prices_include_tax = request.POST.get("prices") == "included"
    hotel.save(update_fields=fields + ["prices_include_tax"])
    messages.success(request, "Tax settings saved. They apply to new check-ins.")
    return redirect("staff_settings")
