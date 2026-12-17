from functools import wraps
from django.shortcuts import render
from core.models import Room


COOKIE_NAME = "stay_uid"
COOKIE_MAX_AGE = 60 * 60 * 24 * 30   # 30 days


def valid_room_session(view_func):
    @wraps(view_func)
    def wrapper(request, hotel_slug, qr_token, *args, **kwargs):
        room = (
            Room.objects.select_related("hotel")
            .filter(hotel__slug=hotel_slug, qr_token=qr_token, is_active=True)
            .first()
        )
        if room is None:
            from django.http import Http404
            raise Http404("Room not found")

        stay = room.active_stay
        if stay is None:
            return render(request, "guest/vacant.html", {
                "room": room, "hotel": room.hotel,
            })

        stay_uid = str(stay.id)
        cookie_uid = request.COOKIES.get(COOKIE_NAME, "")
        is_fresh_scan = request.GET.get("scan") == "1"

        if is_fresh_scan:
            response = view_func(
                request, hotel_slug, qr_token,
                room=room, stay=stay, *args, **kwargs,
            )
            response.set_cookie(
                COOKIE_NAME, stay_uid,
                max_age=COOKIE_MAX_AGE,
                httponly=True, samesite="Lax",
            )
            return response

        if cookie_uid != stay_uid:
            return render(request, "guest/needs_scan.html", {
                "room": room, "hotel": room.hotel,
            })

        return view_func(
            request, hotel_slug, qr_token,
            room=room, stay=stay, *args, **kwargs,
        )

    return wrapper