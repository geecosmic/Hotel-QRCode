from functools import wraps
from django.shortcuts import redirect, render
from django.http import Http404
from django.urls import reverse
from core.models import Room
from django.contrib import messages



COOKIE_NAME = "stay_uid"
COOKIE_MAX_AGE = 60 * 60 * 24 * 30


def valid_room_session(view_func):
    @wraps(view_func)
    def wrapper(request, hotel_slug, qr_token, *args, **kwargs):
        room = (
            Room.objects.select_related("hotel")
            .filter(hotel__slug=hotel_slug, qr_token=qr_token, is_active=True)
            .first()
        )
        if room is None:
            raise Http404("Room not found")

        stay = room.active_stay
        if stay is None:
            return render(request, "guest/vacant.html", {
                "room": room, "hotel": room.hotel,
            })

        cookie_uid = request.COOKIES.get(COOKIE_NAME, "")
        if cookie_uid != str(stay.id):
            verify_url = reverse("guest_verify", kwargs={
                "hotel_slug": hotel_slug,
                "qr_token": qr_token,
            })
            return redirect(verify_url)

        return view_func(request, hotel_slug, qr_token, *args, room=room, stay=stay, **kwargs)

    return wrapper




def superuser_required(view_func):
    """
    Only superusers can access the decorated view.
    Non-superusers are sent back to the rooms grid with a message.
    """
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_superuser:
            messages.error(request, "Only the admin can access that page.")
            return redirect("reception_grid")
        return view_func(request, *args, **kwargs)
    return wrapper









