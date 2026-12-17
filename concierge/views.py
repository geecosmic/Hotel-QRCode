# from django.shortcuts import render
# from core.models import Room, MenuItem, StaySession

# from django.http import HttpResponse
# from django.urls import reverse

# # Create your views here.
# # concierge/views.py
# from django.shortcuts import render, get_object_or_404
# from core.models import Room

# from django.contrib.auth.decorators import login_required
# from django.views.decorators.http import require_POST
# from django.utils import timezone
# from core.models import Hotel, Room, MenuItem, StaySession


import io
import json
import base64
import segno
from decimal import Decimal

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, Http404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.models import Hotel, Room, MenuItem, StaySession
from .models import ServiceRequest
from core.decorators import valid_room_session


# ---------- HELPERS (not used anymore)----------

def _get_room_or_none(hotel_slug, qr_token):
    return (
        Room.objects.select_related("hotel")
        .filter(hotel__slug=hotel_slug, qr_token=qr_token, is_active=True)
        .first()
    )


# ---------- GUEST PORTAL ----------

def guest_hub_view(request, hotel_slug, qr_token):
    room = _get_room_or_none(hotel_slug, qr_token)
    if room is None:
        raise Http404("Room not found")

    stay = room.active_stay
    if stay is None:
        return render(request, "guest/vacant.html", {"room": room, "hotel": room.hotel})

    return render(request, "guest/hub.html", {
        "room": room,
        "hotel": room.hotel,
        "stay": stay,
    })

@valid_room_session
def guest_menu_view(request, hotel_slug, qr_token, room, stay, *args, **kwargs):
    section = kwargs.get("section", "food")

    # ---- POST: Place Order ----
    if request.method == "POST":
        try:
            raw_items = json.loads(request.POST.get("items_json", "[]"))
        except json.JSONDecodeError:
            raw_items = []

        validated = []
        total = Decimal("0")

        for line in raw_items:
            item_id = line.get("id")
            qty = int(line.get("qty", 0) or 0)
            if not item_id or qty < 1:
                continue

            menu_item = MenuItem.objects.filter(
                id=item_id, hotel=room.hotel, is_available=True
            ).first()
            if menu_item is None:
                continue

            price = menu_item.price
            validated.append({
                "id": str(menu_item.id),
                "name": menu_item.name,
                "qty": qty,
                "price": str(price),
            })
            total += price * qty

        if validated:
            ServiceRequest.objects.create(
                hotel=room.hotel,
                room=room,
                stay_session=stay,
                items=validated,
                total_amount=total,
                special_instructions=request.POST.get("special_instructions", "").strip(),
            )
            messages.success(request, "Order placed! It's on its way.")
            return redirect("guest_hub", hotel_slug=hotel_slug, qr_token=qr_token)

        messages.error(request, "Your cart was empty or invalid. Please try again.")
        return redirect("guest_hub", hotel_slug=hotel_slug, qr_token=qr_token)

    # ---- GET: show the menu for the requested section ----
    grouped_menu = {}
    for item in MenuItem.objects.filter(
        hotel=room.hotel, is_available=True, section=section
    ):
        grouped_menu.setdefault(item.category, []).append(item)

    return render(request, "guest/menu.html", {
        "room": room,
        "hotel": room.hotel,
        "stay": stay,
        "grouped_menu": grouped_menu,
        "section": section,
    })
    
    
    
# def guest_menu_view(request, hotel_slug, qr_token, section="food"):
#     room = _get_room_or_none(hotel_slug, qr_token)
#     if room is None:
#         raise Http404("Room not found")

#     stay = room.active_stay
#     if stay is None:
#         return render(request, "guest/vacant.html", {"room": room, "hotel": room.hotel})

#     # ---- POST: Place Order ----
#     if request.method == "POST":
#         try:
#             raw_items = json.loads(request.POST.get("items_json", "[]"))
#         except json.JSONDecodeError:
#             raw_items = []

#         validated = []
#         total = Decimal("0")

#         for line in raw_items:
#             item_id = line.get("id")
#             qty = int(line.get("qty", 0) or 0)
#             if not item_id or qty < 1:
#                 continue

#             menu_item = MenuItem.objects.filter(
#                 id=item_id, hotel=room.hotel, is_available=True
#             ).first()
#             if menu_item is None:
#                 continue

#             price = menu_item.price
#             validated.append({
#                 "id": str(menu_item.id),
#                 "name": menu_item.name,
#                 "qty": qty,
#                 "price": str(price),
#             })
#             total += price * qty

#         if validated:
#             ServiceRequest.objects.create(
#                 hotel=room.hotel,
#                 room=room,
#                 stay_session=stay,
#                 items=validated,
#                 total_amount=total,
#                 special_instructions=request.POST.get("special_instructions", "").strip(),
#             )
#             messages.success(request, "Order placed! It's on its way.")
#             return redirect("guest_hub", hotel_slug=hotel_slug, qr_token=qr_token)

#         messages.error(request, "Your cart was empty or invalid. Please try again.")
#         return redirect("guest_hub", hotel_slug=hotel_slug, qr_token=qr_token)

#     # ---- GET: show the menu for the requested section ----
#     grouped_menu = {}
#     for item in MenuItem.objects.filter(
#         hotel=room.hotel, is_available=True, section=section
#     ):
#         grouped_menu.setdefault(item.category, []).append(item)

#     return render(request, "guest/menu.html", {
#         "room": room,
#         "hotel": room.hotel,
#         "stay": stay,
#         "grouped_menu": grouped_menu,
#         "section": section,
#     })


def guest_bill_view(request, hotel_slug, qr_token):
    room = _get_room_or_none(hotel_slug, qr_token)
    if room is None:
        raise Http404("Room not found")

    stay = room.active_stay
    if stay is None:
        return render(request, "guest/vacant.html", {"room": room, "hotel": room.hotel})

    requests_qs = stay.requests.exclude(status="cancelled").order_by("-created_at")

    return render(request, "guest/bill.html", {
        "room": room,
        "hotel": room.hotel,
        "stay": stay,
        "requests": requests_qs,
    })



# ========(Not used anymore)==========================================
def guest_tracker_partial(request, hotel_slug, qr_token):
    room = _get_room_or_none(hotel_slug, qr_token)
    if room is None:
        return HttpResponse("")
    stay = room.active_stay
    if stay is None:
        return HttpResponse("")
    latest = stay.requests.exclude(status="cancelled").order_by("-created_at").first()
    return render(request, "guest/partials/active_tracker.html", {
        "hotel": room.hotel,
        "room": room,
        "stay": stay,
        "latest": latest,
    })
# =======================================================================================




# ---------- RECEPTION ----------

@login_required
def reception_grid_view(request):
    rooms = Room.objects.select_related("hotel").order_by("hotel__name", "room_number")
    room_data = []
    for r in rooms:
        stay = r.active_stay
        room_data.append({"room": r, "stay": stay})
    return render(request, "staff/rooms_grid.html", {
        "room_data": room_data,
        "active_tab": "rooms",
    })


@login_required
@require_POST
def room_checkin_view(request, room_id):
    room = get_object_or_404(Room, id=room_id)
    if room.active_stay is not None:
        messages.error(request, f"Room {room.room_number} already has a guest checked in.")
        return redirect("reception_grid")

    guest_name = request.POST.get("guest_name", "").strip()
    if not guest_name:
        messages.error(request, "Guest name is required.")
        return redirect("reception_grid")

    StaySession.objects.create(
        hotel=room.hotel,
        room=room,
        guest_name=guest_name,
        status="active",
    )
    messages.success(request, f"Checked {guest_name} into Room {room.room_number}.")
    return redirect("reception_grid")


@login_required
def stay_folio_view(request, stay_id):
    stay = get_object_or_404(StaySession.objects.select_related("room", "hotel"), id=stay_id)
    requests_qs = stay.requests.exclude(status="cancelled").order_by("created_at")
    return render(request, "staff/folio.html", {
        "stay": stay,
        "room": stay.room,
        "hotel": stay.hotel,
        "requests": requests_qs,
        "active_tab": "rooms",
    })


@login_required
@require_POST
def stay_checkout_view(request, stay_id):
    stay = get_object_or_404(StaySession, id=stay_id)
    if stay.status != "active":
        messages.error(request, "That stay is already checked out.")
        return redirect("reception_grid")

    stay.status = "checked_out"
    stay.checked_out_at = timezone.now()
    stay.save(update_fields=["status", "checked_out_at"])
    messages.success(request, f"Checked out {stay.guest_name} (Room {stay.room.room_number}).")
    return redirect("reception_grid")


# ---------- STAFF ORDER BOARD (Kitchen / Bar) ----------

def _order_columns():
    today = timezone.localdate()
    pending = (
        ServiceRequest.objects.filter(status="pending")
        .select_related("room", "stay_session").order_by("created_at")
    )
    in_progress = (
        ServiceRequest.objects.filter(status="in_progress")
        .select_related("room", "stay_session").order_by("created_at")
    )
    completed = (
        ServiceRequest.objects.filter(status="completed", created_at__date=today)
        .select_related("room", "stay_session").order_by("-created_at")
    )
    return pending, in_progress, completed


@login_required
def staff_orders_board_view(request):
    pending, in_progress, completed = _order_columns()
    latest_id = (
        ServiceRequest.objects.order_by("-created_at")
        .values_list("id", flat=True).first()
    )
    return render(request, "staff/orders_board.html", {
        "pending": pending,
        "in_progress": in_progress,
        "completed": completed,
        "latest_request_id": str(latest_id) if latest_id else "",
        "active_tab": "orders",
    })


@login_required
def staff_orders_poll_partial(request):
    pending, in_progress, completed = _order_columns()
    latest_id = (
        ServiceRequest.objects.order_by("-created_at")
        .values_list("id", flat=True).first()
    )
    return render(request, "staff/partials/orders_columns.html", {
        "pending": pending,
        "in_progress": in_progress,
        "completed": completed,
        "latest_request_id": str(latest_id) if latest_id else "",
        "active_tab": "orders",
    })


@login_required
@require_POST
def advance_request_status(request, req_id):
    req = get_object_or_404(ServiceRequest, id=req_id)
    if req.status == "pending":
        req.status = "in_progress"
    elif req.status == "in_progress":
        req.status = "completed"
    req.save(update_fields=["status"])

    pending, in_progress, completed = _order_columns()
    latest_id = (
        ServiceRequest.objects.order_by("-created_at")
        .values_list("id", flat=True).first()
    )
    return render(request, "staff/partials/orders_columns.html", {
        "pending": pending,
        "in_progress": in_progress,
        "completed": completed,
        "latest_request_id": str(latest_id) if latest_id else "",
        "active_tab": "orders",
    })


# ---------- STAFF MENU MANAGEMENT ----------


# ---------- STAFF MENU MANAGEMENT ----------

@login_required
def staff_menu_list(request):
    items = MenuItem.objects.select_related("hotel").order_by("category", "name")

    # All distinct categories for the dropdown (data-driven)
    categories = (
        items.exclude(category__isnull=True)
             .exclude(category__exact="")
             .values_list("category", flat=True)
             .distinct()
             .order_by("category")
    )

    # Read the filter from the querystring
    selected_category = request.GET.get("category", "").strip()
    if selected_category:
        items = items.filter(category=selected_category)

    grouped = {}
    for item in items:
        grouped.setdefault(item.category, []).append(item)

    return render(request, "staff/menu_list.html", {
        "grouped": grouped,
        "hotel": Hotel.objects.first(),
        "categories": categories,
        "selected_category": selected_category,
        "active_tab": "menu",
    })


@login_required
def staff_menu_add(request):
    back_category = request.POST.get("category_filter", "").strip()

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        category = request.POST.get("category", "").strip()
        section = request.POST.get("section", "food").strip()
        if section not in ("food", "drinks"):
            section = "food"
        price = request.POST.get("price", "").strip()
        description = request.POST.get("description", "").strip()
        hotel = Hotel.objects.first()

        if not name or not category or not price:
            messages.error(request, "Name, category, and price are required.")
            return _menu_redirect(back_category)

        try:
            price_dec = Decimal(price)
        except Exception:
            messages.error(request, "Price must be a number.")
            return _menu_redirect(back_category)

        MenuItem.objects.create(
            hotel=hotel,
            name=name,
            category=category,
            section=section,
            price=price_dec,
            description=description,
            is_available=True,
        )
        messages.success(request, f"Added {name}.")
        return _menu_redirect(back_category)

    return _menu_redirect(back_category)


def _menu_redirect(back_category):
    if back_category:
        return redirect(f"{reverse('staff_menu_list')}?category={back_category}")
    return redirect("staff_menu_list")


@login_required
def staff_menu_edit(request, item_id):
    item = get_object_or_404(MenuItem, id=item_id)
    back_category = request.POST.get("category_filter", "") or request.GET.get("category", "")
    back_category = back_category.strip()

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        category = request.POST.get("category", "").strip()
        section = request.POST.get("section", "food").strip()
        if section not in ("food", "drinks"):
            section = "food"
        price = request.POST.get("price", "").strip()
        description = request.POST.get("description", "").strip()

        if not name or not category or not price:
            messages.error(request, "Name, category, and price are required.")
            return _menu_redirect(back_category)

        try:
            price_dec = Decimal(price)
        except Exception:
            messages.error(request, "Price must be a number.")
            return _menu_redirect(back_category)

        item.name = name
        item.category = category
        item.section = section
        item.price = price_dec
        item.description = description
        item.save()
        messages.success(request, f"Updated {name}.")
        return _menu_redirect(back_category)

    return render(request, "staff/menu_edit.html", {
        "item": item,
        "selected_category": back_category,
        "active_tab": "menu",
    })


@login_required
@require_POST
def staff_menu_toggle(request, item_id):
    item = get_object_or_404(MenuItem, id=item_id)
    item.is_available = not item.is_available
    item.save(update_fields=["is_available"])
    state = "shown" if item.is_available else "hidden"
    messages.success(request, f"{item.name} is now {state}.")
    back_category = request.POST.get("category_filter", "").strip()
    return _menu_redirect(back_category)


# @login_required
# def staff_menu_list(request):
#     items = MenuItem.objects.select_related("hotel").order_by("category", "name")

#     # All distinct categories for the dropdown (data-driven)
#     categories = (
#         items.exclude(category__isnull=True)
#              .exclude(category__exact="")
#              .values_list("category", flat=True)
#              .distinct()
#              .order_by("category")
#     )

#     # Read the filter from the querystring
#     selected_category = request.GET.get("category", "").strip()
#     if selected_category:
#         items = items.filter(category=selected_category)

#     grouped = {}
#     for item in items:
#         grouped.setdefault(item.category, []).append(item)

#     return render(request, "staff/menu_list.html", {
#         "grouped": grouped,
#         "hotel": Hotel.objects.first(),
#         "categories": categories,
#         "selected_category": selected_category,
#         "active_tab": "menu",
#     })

# @login_required
# def staff_menu_add(request):
#     if request.method == "POST":
#         name = request.POST.get("name", "").strip()
#         category = request.POST.get("category", "").strip()
#         section = request.POST.get("section", "food").strip()
#         if section not in ("food", "drinks"):
#             section = "food"
#         price = request.POST.get("price", "").strip()
#         description = request.POST.get("description", "").strip()
#         hotel = Hotel.objects.first()

#         if not name or not category or not price:
#             messages.error(request, "Name, category, and price are required.")
#             return redirect("staff_menu_list")

#         try:
#             price_dec = Decimal(price)
#         except Exception:
#             messages.error(request, "Price must be a number.")
#             return redirect("staff_menu_list")

#         MenuItem.objects.create(
#             hotel=hotel,
#             name=name,
#             category=category,
#             section=section,
#             price=price_dec,
#             description=description,
#             is_available=True,
#         )
#         messages.success(request, f"Added {name}.")
#         return redirect("staff_menu_list")

#     return redirect("staff_menu_list")


# @login_required
# def staff_menu_edit(request, item_id):
#     item = get_object_or_404(MenuItem, id=item_id)

#     if request.method == "POST":
#         name = request.POST.get("name", "").strip()
#         category = request.POST.get("category", "").strip()
#         section = request.POST.get("section", "food").strip()
#         if section not in ("food", "drinks"):
#             section = "food"
#         price = request.POST.get("price", "").strip()
#         description = request.POST.get("description", "").strip()

#         if not name or not category or not price:
#             messages.error(request, "Name, category, and price are required.")
#             return redirect("staff_menu_list")

#         try:
#             price_dec = Decimal(price)
#         except Exception:
#             messages.error(request, "Price must be a number.")
#             return redirect("staff_menu_list")

#         item.name = name
#         item.category = category
#         item.section = section
#         item.price = price_dec
#         item.description = description
#         item.save()
#         messages.success(request, f"Updated {name}.")
#         return redirect("staff_menu_list")

#     return render(request, "staff/menu_edit.html", {
#         "item": item,
#         "active_tab": "menu",
#     })


# @login_required
# @require_POST
# def staff_menu_toggle(request, item_id):
#     item = get_object_or_404(MenuItem, id=item_id)
#     item.is_available = not item.is_available
#     item.save(update_fields=["is_available"])
#     state = "shown" if item.is_available else "hidden"
#     messages.success(request, f"{item.name} is now {state}.")
#     return redirect("staff_menu_list")


# ---------- HOTEL SETTINGS ----------

@login_required
def staff_settings(request):
    hotel = Hotel.objects.first()
    return render(request, "staff/settings.html", {
        "hotel": hotel,
        "active_tab": "settings",
    })


@login_required
@require_POST
def staff_settings_save(request):
    hotel = Hotel.objects.first()
    if hotel is None:
        messages.error(request, "No hotel configured.")
        return redirect("staff_settings")

    name = request.POST.get("name", "").strip()
    wifi_ssid = request.POST.get("wifi_ssid", "").strip()
    wifi_password = request.POST.get("wifi_password", "").strip()
    currency_symbol = request.POST.get("currency_symbol", "").strip()
    primary_color = request.POST.get("primary_color", "").strip()

    if not name:
        messages.error(request, "Hotel name is required.")
        return redirect("staff_settings")

    if primary_color and not primary_color.startswith("#"):
        primary_color = "#" + primary_color

    hotel.name = name
    hotel.wifi_ssid = wifi_ssid
    hotel.wifi_password = wifi_password
    hotel.currency_symbol = currency_symbol or "₦"
    hotel.primary_color = primary_color or "#0F172A"
    hotel.save()

    messages.success(request, "Hotel settings updated.")
    return redirect("staff_settings")


# ---------- QR CODES (stub — Part 14 will replace with real page) ----------

# ---------- QR CODE PRINT PAGE ----------

@login_required
def reception_qr_codes_view(request):
    rooms = Room.objects.select_related("hotel").order_by("room_number")
    hotel = rooms.first().hotel if rooms.exists() else None

    cards = []
    for room in rooms:
        # Build the guest URL: https://<host>/h/<slug>/r/<token>/?scan=1
        guest_path = reverse("guest_hub", kwargs={
            "hotel_slug": room.hotel.slug,
            "qr_token": room.qr_token,
        })
        full_url = request.build_absolute_uri(guest_path) + "?scan=1"

        # Generate an SVG QR code in memory
        qr = segno.make(full_url, error="m")
        buf = io.BytesIO()
        qr.save(buf, kind="svg", scale=6, border=2, xmldecl=False, svgns=True)
        svg_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        cards.append({
            "room": room,
            "url": full_url,
            "qr_svg_b64": svg_b64,
        })

    return render(request, "staff/qr_codes.html", {
        "cards": cards,
        "hotel": hotel,
        "active_tab": "qr",
    })


# ---------- STAFF ROOM MANAGEMENT ----------

@login_required
def staff_rooms_list(request):
    rooms = Room.objects.select_related("hotel").order_by("room_number")
    hotel = Hotel.objects.first()
    return render(request, "staff/rooms_manage_list.html", {
        "rooms": rooms,
        "hotel": hotel,
        "active_tab": "rooms",
    })


@login_required
@require_POST
def staff_rooms_add(request):
    hotel = Hotel.objects.first()
    if hotel is None:
        messages.error(request, "No hotel configured. Add one in admin first.")
        return redirect("staff_rooms_list")

    room_number = request.POST.get("room_number", "").strip()
    floor = request.POST.get("floor", "").strip()

    if not room_number:
        messages.error(request, "Room number is required.")
        return redirect("staff_rooms_list")

    if Room.objects.filter(hotel=hotel, room_number=room_number).exists():
        messages.error(request, f"Room {room_number} already exists.")
        return redirect("staff_rooms_list")

    # qr_token auto-generates via model default
    Room.objects.create(hotel=hotel, room_number=room_number, floor=floor, is_active=True)
    messages.success(request, f"Room {room_number} added. A QR code is ready on the QR Codes page.")
    return redirect("staff_rooms_list")


@login_required
def staff_rooms_edit(request, room_id):
    room = get_object_or_404(Room, id=room_id)

    if request.method == "POST":
        room_number = request.POST.get("room_number", "").strip()
        floor = request.POST.get("floor", "").strip()

        if not room_number:
            messages.error(request, "Room number is required.")
            return redirect("staff_rooms_edit", room_id=room.id)

        if Room.objects.filter(hotel=room.hotel, room_number=room_number).exclude(id=room.id).exists():
            messages.error(request, f"Room {room_number} already exists.")
            return redirect("staff_rooms_edit", room_id=room.id)

        room.room_number = room_number
        room.floor = floor
        room.save(update_fields=["room_number", "floor"])
        messages.success(request, "Room updated.")
        return redirect("staff_rooms_list")

    return render(request, "staff/rooms_manage_edit.html", {
        "room": room,
        "active_tab": "rooms",
    })


@login_required
@require_POST
def staff_rooms_toggle(request, room_id):
    room = get_object_or_404(Room, id=room_id)
    room.is_active = not room.is_active
    room.save(update_fields=["is_active"])
    state = "active" if room.is_active else "inactive"
    messages.success(request, f"Room {room.room_number} is now {state}.")
    return redirect("staff_rooms_list")


@login_required
@require_POST
def staff_rooms_delete(request, room_id):
    room = get_object_or_404(Room, id=room_id)

    if room.stay_sessions.exists():
        messages.error(
            request,
            f"Cannot delete Room {room.room_number} — it has stay history. "
            f"Deactivate it instead to hide it from guests.",
        )
        return redirect("staff_rooms_list")

    number = room.room_number
    room.delete()
    messages.success(request, f"Room {number} deleted.")
    return redirect("staff_rooms_list")

# ---------- RECEPTION ----------

# @login_required
# def reception_grid_view(request):
#     """List all rooms for the staff member's hotel(s). For v1: all rooms in DB."""
#     rooms = Room.objects.select_related("hotel").order_by("hotel__name", "room_number")
#     room_data = []
#     for r in rooms:
#         stay = r.active_stay
#         room_data.append({"room": r, "stay": stay})
#     return render(request, "staff/rooms_grid.html", {
#         "room_data": room_data,
#         "active_tab": "rooms",
#     })

# @login_required
# @require_POST
# def room_checkin_view(request, room_id):
#     """Check a guest into a vacant room."""
#     room = get_object_or_404(Room, id=room_id)
#     if room.active_stay is not None:
#         messages.error(request, f"Room {room.room_number} already has a guest checked in.")
#         return redirect("reception_grid")

#     guest_name = request.POST.get("guest_name", "").strip()
#     guest_phone = request.POST.get("guest_phone", "").strip()
#     if not guest_name:
#         messages.error(request, "Guest name is required.")
#         return redirect("reception_grid")

#     StaySession.objects.create(
#         hotel=room.hotel,
#         room=room,
#         guest_name=guest_name,
#         status="active",
#     )
#     messages.success(request, f"Checked {guest_name} into Room {room.room_number}.")
#     return redirect("reception_grid")


# @login_required
# def stay_folio_view(request, stay_id):
#     """Show the full folio for a stay — every order, with total."""
#     stay = get_object_or_404(StaySession.objects.select_related("room", "hotel"), id=stay_id)
#     requests_qs = stay.requests.exclude(status="cancelled").order_by("created_at")
#     return render(request, "staff/folio.html", {
#         "stay": stay,
#         "room": stay.room,
#         "hotel": stay.hotel,
#         "requests": requests_qs,
#         "active_tab": "rooms",
#     })

# @login_required
# @require_POST
# def stay_checkout_view(request, stay_id):
#     """Mark a stay settled and checked out."""
#     stay = get_object_or_404(StaySession, id=stay_id)
#     if stay.status != "active":
#         messages.error(request, "That stay is already checked out.")
#         return redirect("reception_grid")

#     stay.status = "checked_out"
#     stay.checked_out_at = timezone.now()
#     stay.save(update_fields=["status", "checked_out_at"])
#     messages.success(request, f"Checked out {stay.guest_name} (Room {stay.room.room_number}).")
#     return redirect("reception_grid")




# def guest_hub_view(request, hotel_slug, qr_token):
#     room = get_object_or_404(
#         Room.objects.select_related("hotel"),
#         hotel__slug=hotel_slug,
#         qr_token=qr_token,
#         is_active=True,
#     )
#     stay = room.active_stay

#     if stay is None:
#         return render(request, "guest/vacant.html", {"room": room, "hotel": room.hotel})

#     return render(request, "guest/hub.html", {
#         "room": room,
#         "hotel": room.hotel,
#         "stay": stay,
#     })
    
    
    
    
    
# # ---------- STAFF ORDER BOARD (Kitchen / Bar) ----------

# def _order_columns():
#     """Queries the three columns: pending, in_progress, completed today."""
#     today = timezone.localdate()
#     pending = (
#         ServiceRequest.objects
#         .filter(status="pending")
#         .select_related("room", "stay_session")
#         .order_by("created_at")
#     )
#     in_progress = (
#         ServiceRequest.objects
#         .filter(status="in_progress")
#         .select_related("room", "stay_session")
#         .order_by("created_at")
#     )
#     completed = (
#         ServiceRequest.objects
#         .filter(status="completed", created_at__date=today)
#         .select_related("room", "stay_session")
#         .order_by("-created_at")
#     )
#     return pending, in_progress, completed


# @login_required
# def staff_orders_board_view(request):
#     pending, in_progress, completed = _order_columns()
#     latest_id = (
#         ServiceRequest.objects.order_by("-created_at")
#         .values_list("id", flat=True)
#         .first()
#     )
#     return render(request, "staff/orders_board.html", {
#         "pending": pending,
#         "in_progress": in_progress,
#         "completed": completed,
#         "latest_request_id": str(latest_id) if latest_id else "",
#         "active_tab": "orders",
#     })


# @login_required
# def staff_orders_poll_partial(request):
#     pending, in_progress, completed = _order_columns()
#     latest_id = (
#         ServiceRequest.objects.order_by("-created_at")
#         .values_list("id", flat=True)
#         .first()
#     )
#     return render(request, "staff/partials/orders_columns.html", {
#         "pending": pending,
#         "in_progress": in_progress,
#         "completed": completed,
#         "latest_request_id": str(latest_id) if latest_id else "",
#         "active_tab": "orders",
#     })


# @login_required
# @require_POST
# def advance_request_status(request, req_id):
#     req = get_object_or_404(ServiceRequest, id=req_id)
#     if req.status == "pending":
#         req.status = "in_progress"
#     elif req.status == "in_progress":
#         req.status = "completed"
#     req.save(update_fields=["status"])
#     pending, in_progress, completed = _order_columns()
#     latest_id = (
#         ServiceRequest.objects.order_by("-created_at")
#         .values_list("id", flat=True)
#         .first()
#     )
#     return render(request, "staff/partials/orders_columns.html", {
#         "pending": pending,
#         "in_progress": in_progress,
#         "completed": completed,
#         "latest_request_id": str(latest_id) if latest_id else "",
#         "active_tab": "orders",
#     })
    
    
    

# # ---------- STAFF MENU MANAGEMENT ----------

# @login_required
# def staff_menu_list(request):
#     items = MenuItem.objects.select_related("hotel").order_by("category", "name")
#     grouped = {}
#     for item in items:
#         grouped.setdefault(item.category, []).append(item)
#     return render(request, "staff/menu_list.html", {
#         "grouped": grouped,
#         "active_tab": "menu",
#     })


# @login_required
# def staff_menu_add(request):
#     if request.method == "POST":
#         name = request.POST.get("name", "").strip()
#         category = request.POST.get("category", "").strip()
#         price = request.POST.get("price", "").strip()
#         description = request.POST.get("description", "").strip()
#         hotel = Hotel.objects.first()   # single-hotel app: use the one hotel

#         if not name or not category or not price:
#             messages.error(request, "Name, category, and price are required.")
#             return redirect("staff_menu_list")

#         try:
#             price_dec = Decimal(price)
#         except Exception:
#             messages.error(request, "Price must be a number.")
#             return redirect("staff_menu_list")

#         MenuItem.objects.create(
#             hotel=hotel,
#             name=name,
#             category=category,
#             price=price_dec,
#             description=description,
#             is_available=True,
#         )
#         messages.success(request, f"Added {name}.")
#         return redirect("staff_menu_list")

#     return redirect("staff_menu_list")


# @login_required
# def staff_menu_edit(request, item_id):
#     item = get_object_or_404(MenuItem, id=item_id)
#     if request.method == "POST":
#         name = request.POST.get("name", "").strip()
#         category = request.POST.get("category", "").strip()
#         price = request.POST.get("price", "").strip()
#         description = request.POST.get("description", "").strip()

#         if not name or not category or not price:
#             messages.error(request, "Name, category, and price are required.")
#             return redirect("staff_menu_list")

#         try:
#             price_dec = Decimal(price)
#         except Exception:
#             messages.error(request, "Price must be a number.")
#             return redirect("staff_menu_list")

#         item.name = name
#         item.category = category
#         item.price = price_dec
#         item.description = description
#         item.save()
#         messages.success(request, f"Updated {name}.")
#         return redirect("staff_menu_list")

#     return render(request, "staff/menu_edit.html", {
#         "item": item,
#         "active_tab": "menu",
#     })


# @login_required
# @require_POST
# def staff_menu_toggle(request, item_id):
#     item = get_object_or_404(MenuItem, id=item_id)
#     item.is_available = not item.is_available
#     item.save(update_fields=["is_available"])
#     state = "shown" if item.is_available else "hidden"
#     messages.success(request, f"{item.name} is now {state}.")
#     return redirect("staff_menu_list")
  
  
  


# # ---------- HOTEL SETTINGS ----------

# @login_required
# def staff_settings(request):
#     hotel = Hotel.objects.first()
#     return render(request, "staff/settings.html", {
#         "hotel": hotel,
#         "active_tab": "settings",
#     })


# @login_required
# @require_POST
# def staff_settings_save(request):
#     hotel = Hotel.objects.first()
#     if hotel is None:
#         messages.error(request, "No hotel configured.")
#         return redirect("staff_settings")

#     name = request.POST.get("name", "").strip()
#     wifi_ssid = request.POST.get("wifi_ssid", "").strip()
#     wifi_password = request.POST.get("wifi_password", "").strip()
#     currency_symbol = request.POST.get("currency_symbol", "").strip()
#     primary_color = request.POST.get("primary_color", "").strip()

#     if not name:
#         messages.error(request, "Hotel name is required.")
#         return redirect("staff_settings")

#     if primary_color and not primary_color.startswith("#"):
#         primary_color = "#" + primary_color

#     hotel.name = name
#     hotel.wifi_ssid = wifi_ssid
#     hotel.wifi_password = wifi_password
#     hotel.currency_symbol = currency_symbol or "₦"
#     hotel.primary_color = primary_color or "#0F172A"
#     hotel.save()

#     messages.success(request, "Hotel settings updated.")
#     return redirect("staff_settings")
  
  
#   #===========STUBS (to be replaced in later parts)===================================


# @login_required
# def reception_qr_codes_view(request):
#     return render(request, "staff/qr_codes.html", {"active_tab": "qr"})    
    
# # ===========================================================================================    
    
       
    
# # ---------- GUEST BILL + TRACKER ----------

# def guest_bill_view(request, hotel_slug, qr_token):
#     room = _get_room_or_none(hotel_slug, qr_token)
#     if room is None:
#         from django.http import Http404
#         raise Http404("Room not found")

#     stay = room.active_stay
#     if stay is None:
#         return render(request, "guest/vacant.html", {"room": room, "hotel": room.hotel})

#     requests_qs = stay.requests.exclude(status="cancelled").order_by("-created_at")

#     return render(request, "guest/bill.html", {
#         "room": room,
#         "hotel": room.hotel,
#         "stay": stay,
#         "requests": requests_qs,
#     })


# def guest_tracker_partial(request, hotel_slug, qr_token):
#     """Returns just the tracker pill HTML — polled every 8s by the hub."""
#     room = _get_room_or_none(hotel_slug, qr_token)
#     if room is None:
#         return HttpResponse("")

#     stay = room.active_stay
#     if stay is None:
#         return HttpResponse("")

#     latest = (
#         stay.requests.exclude(status="cancelled")
#         .order_by("-created_at").first()
#     )
#     return render(request, "guest/partials/active_tracker.html", {
#         "hotel": room.hotel,
#         "room": room,
#         "stay": stay,
#         "latest": latest,
#     })


# import json
# from decimal import Decimal

# from django.shortcuts import render, redirect, get_object_or_404
# from django.contrib import messages

# from core.models import Room, MenuItem
# from .models import ServiceRequest


# def _get_room_or_none(hotel_slug, qr_token):
#     """Resolve (hotel, token) to a Room, or None if invalid/inactive."""
#     return (
#         Room.objects.select_related("hotel")
#         .filter(hotel__slug=hotel_slug, qr_token=qr_token, is_active=True)
#         .first()
#     )


# def guest_hub_view(request, hotel_slug, qr_token):
#     room = _get_room_or_none(hotel_slug, qr_token)
#     if room is None:
#         from django.http import Http404
#         raise Http404("Room not found")

#     stay = room.active_stay
#     if stay is None:
#         return render(request, "guest/vacant.html", {"room": room, "hotel": room.hotel})

#     return render(request, "guest/hub.html", {
#         "room": room, "hotel": room.hotel, "stay": stay,
#     })


# def guest_menu_view(request, hotel_slug, qr_token, section="food"):
#     room = _get_room_or_none(hotel_slug, qr_token)
#     if room is None:
#         from django.http import Http404
#         raise Http404("Room not found")

#     stay = room.active_stay
#     if stay is None:
#         return render(request, "guest/vacant.html", {"room": room, "hotel": room.hotel})

#     # ---- Handle the "Place Order" POST ----
#     if request.method == "POST":
#         try:
#             raw_items = json.loads(request.POST.get("items_json", "[]"))
#         except json.JSONDecodeError:
#             raw_items = []

#         validated = []
#         total = Decimal("0")

#         for line in raw_items:
#             # NEVER trust price or name from the client.
#             # Look the item up from the DB, scoped to THIS hotel only.
#             item_id = line.get("id")
#             qty = int(line.get("qty", 0) or 0)
#             if not item_id or qty < 1:
#                 continue

#             menu_item = MenuItem.objects.filter(
#                 id=item_id, hotel=room.hotel, is_available=True
#             ).first()
#             if menu_item is None:
#                 continue  # tampered / deleted / wrong hotel -> ignore silently

#             price = menu_item.price        # price comes from DB
#             validated.append({
#                 "id": str(menu_item.id),
#                 "name": menu_item.name,
#                 "qty": qty,
#                 "price": str(price),
#             })
#             total += price * qty

#         if validated:
#             ServiceRequest.objects.create(
#                 hotel=room.hotel,
#                 room=room,
#                 stay_session=stay,
#                 items=validated,
#                 total_amount=total,
#                 special_instructions=request.POST.get("special_instructions", "").strip(),
#             )
#             messages.success(request, "Order placed! It's on its way.")
#             return redirect("guest_hub", hotel_slug=hotel_slug, qr_token=qr_token)

#         messages.error(request, "Your cart was empty or invalid. Please try again.")
#         return redirect("guest_menu", hotel_slug=hotel_slug, qr_token=qr_token)

#     # ---- GET: show the menu ----
#     grouped_menu = {}
#     for item in MenuItem.objects.filter(hotel=room.hotel, is_available=True,section=section,):
#         grouped_menu.setdefault(item.category, []).append(item)

#     return render(request, "guest/menu.html", {
#         "room": room,
#         "hotel": room.hotel,
#         "stay": stay,
#         "grouped_menu": grouped_menu,
#         "section": section,  # add this so the template knows which tab is active

#     })
    