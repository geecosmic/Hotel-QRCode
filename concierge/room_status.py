"""Mark rooms as available, being cleaned or under maintenance."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from core.models import Room


@login_required
def room_status_page(request):
    if request.method == "POST":
        room = get_object_or_404(Room, hotel=request.hotel, id=request.POST.get("room_id"))
        status = request.POST.get("status")
        if status in dict(Room.STATUS_CHOICES):
            room.status = status
            note = request.POST.get("note", "").strip()[:120]
            room.status_note = "" if status == "available" else note
            room.save(update_fields=["status", "status_note"])
            messages.success(request, f"Room {room.room_number}: {room.get_status_display()}.")
        return redirect("room_status")

    rooms = Room.objects.filter(hotel=request.hotel).order_by("room_number")
    return render(request, "staff/room_status.html", {
        "rooms": rooms, "choices": Room.STATUS_CHOICES,
        "hotel": request.hotel, "active_tab": "rooms",
    })
