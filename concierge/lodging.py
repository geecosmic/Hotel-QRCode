"""Full hotel registration, for hotels that use this app for lodging."""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from core.decorators import superuser_required
from core.models import GuestRegistration, Room, StaySession


class RegistrationForm(forms.ModelForm):
    class Meta:
        model = GuestRegistration
        exclude = ["stay", "nights_billed", "created_by", "created_at"]
        widgets = {
            "date_of_birth": forms.DateInput(attrs={"type": "date"}),
            "expected_departure": forms.DateInput(attrs={"type": "date"}),
            "address": forms.Textarea(attrs={"rows": 2}),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "w-full border border-slate-300 rounded-xl p-3 text-sm"


@login_required
def register_guest(request, room_id):
    room = get_object_or_404(Room, id=room_id, hotel=request.hotel)
    
    if room.status != "available":
        messages.error(request, f"Room {room.room_number} is not ready: {room.get_status_display()}.")
        return redirect("reception_grid")
    
    form = RegistrationForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            room = Room.objects.select_for_update().get(id=room.id)
            if room.active_stay is not None:
                messages.error(request, f"Room {room.room_number} is already occupied.")
                return redirect("reception_grid")
            data = form.cleaned_data
            # Last name goes last: guests verify with it after scanning the QR code.
            stay = StaySession.objects.create(
                hotel=room.hotel, room=room,
                guest_name=f"{data['first_name']} {data['last_name']}"[:150])
            registration = form.save(commit=False)
            registration.stay = stay
            registration.created_by = request.user
            registration.nights_billed = 1
            registration.save()
            stay.recalculate_total()
        messages.success(request, f"Registered {stay.guest_name} into Room {room.room_number}.")
        return redirect("stay_folio", stay_id=stay.id)

    return render(request, "staff/register.html", {
        "form": form, "room": room, "hotel": room.hotel, "active_tab": "reception"})


@login_required
@superuser_required
def registration_record(request, stay_id):
    record = get_object_or_404(GuestRegistration, stay_id=stay_id, stay__hotel=request.hotel)
    rows = [(field.label, getattr(record, name) or "-")
            for name, field in RegistrationForm().fields.items()]
    return render(request, "staff/register.html", {
        "rows": rows, "stay": record.stay, "hotel": record.stay.hotel})


class RoomChargeMiddleware:
    """Adds each new night to the bill the next time anyone uses the app."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        hotel = getattr(request, "hotel", None)
        regs = (GuestRegistration.objects.filter(hotel=hotel, stay__status="active")
                .select_related("stay") if hotel else [])
        for reg in regs:
            if reg.nights != reg.nights_billed:
                reg.nights_billed = reg.nights
                reg.save(update_fields=["nights_billed"])
                reg.stay.recalculate_total()
        return self.get_response(request)
    


# import time
# import logging

# logger = logging.getLogger(__name__)    
    
# class RequestTimingMiddleware:
#     def __init__(self, get_response):
#         self.get_response = get_response

#     def __call__(self, request):
#         start = time.perf_counter()
#         response = self.get_response(request)
#         duration_ms = (time.perf_counter() - start) * 1000
#         logger.info(
#             "TIMING %s %s status=%s duration=%.1fms",
#             request.method, request.path, response.status_code, duration_ms,
#         )
#         return response