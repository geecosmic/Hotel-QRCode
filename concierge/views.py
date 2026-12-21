
import base64
import io
import json
import time
from decimal import Decimal
from django.db import models
import segno
from django.contrib import messages
from django.contrib.auth.decorators import login_required
# from core.decorators import valid_room_session, COOKIE_NAME, COOKIE_MAX_AGE, superuser_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.contrib.auth.models import User
from core.decorators import COOKIE_MAX_AGE, COOKIE_NAME, valid_room_session, superuser_required
from core.models import Hotel, MenuItem, Room, StaySession, generate_room_token,Category, Payment

from .models import ServiceRequest

# ---------- HELPERS (not used anymore)----------

def _get_room_or_none(hotel_slug, qr_token):
    return (
        Room.objects.select_related("hotel")
        .filter(hotel__slug=hotel_slug, qr_token=qr_token, is_active=True)
        .first()
    )


# ---------- GUEST PORTAL ----------

@valid_room_session
def guest_hub_view(request, hotel_slug, qr_token, room, stay, *args, **kwargs):
    return render(request, "guest/hub.html", {
        "room": room,
        "hotel": room.hotel,
        "stay": stay,
    })


@valid_room_session
def guest_bill_view(request, hotel_slug, qr_token, room, stay, *args, **kwargs):
    requests_qs = stay.requests.order_by("-created_at")
    return render(request, "guest/bill.html", {
        "room": room,
        "hotel": room.hotel,
        "stay": stay,
        "requests": requests_qs,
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

    # ---- GET: show the menu for the requested section, ordered by Category.sort_order ----
    cats = list(
        Category.objects.filter(hotel=room.hotel, section=section)
        .order_by("sort_order", "name")
    )
    cat_order = {c.name: c.sort_order for c in cats}

    items = MenuItem.objects.filter(
        hotel=room.hotel, is_available=True, section=section
    )
    items = sorted(
        items,
        key=lambda i: (cat_order.get(i.category, 9999), i.category, i.name),
    )

    grouped_menu = {}
    for item in items:
        grouped_menu.setdefault(item.category, []).append(item)
        
        
    context = {
        "room": room,
        "hotel": room.hotel,
        "stay": stay,
        "grouped_menu": grouped_menu,
        "section": section,
    }    
        
    # HTMX partial — return only the menu items
    if request.GET.get("partial") == "1":
        return render(request, "guest/partials/menu_items.html", context)

    return render(request, "guest/menu.html", context)

    

    # return render(request, "guest/menu.html", {
    #     "room": room,
    #     "hotel": room.hotel,
    #     "stay": stay,
    #     "grouped_menu": grouped_menu,
    #     "section": section,
    # })
    
    
    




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
        room_data.append({"room": r, "stay": r.active_stay})

    # Counts for the filter pills
    total_rooms = len(room_data)
    vacant_count = sum(1 for e in room_data if e["stay"] is None)
    occupied_count = total_rooms - vacant_count

    # Filter from querystring
    filter_status = request.GET.get("status", "all").strip()
    if filter_status == "vacant":
        room_data = [e for e in room_data if e["stay"] is None]
    elif filter_status == "occupied":
        room_data = [e for e in room_data if e["stay"] is not None]

    # Optional search by room number
    q = request.GET.get("q", "").strip()
    if q:
        room_data = [e for e in room_data if q.lower() in e["room"].room_number.lower()]

    return render(request, "staff/rooms_grid.html", {
        "room_data": room_data,
        "total_rooms": total_rooms,
        "vacant_count": vacant_count,
        "occupied_count": occupied_count,
        "filter_status": filter_status,
        "q": q,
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
    stay = get_object_or_404(
        StaySession.objects.select_related("room", "hotel"), id=stay_id
    )
    requests_qs = stay.requests.exclude(status="cancelled").order_by("-created_at")
    payments = stay.payments.select_related("recorded_by").order_by("-created_at")

    return render(request, "staff/folio.html", {
        "stay": stay,
        "room": stay.room,
        "hotel": stay.hotel,
        "requests": requests_qs,
        "payments": payments,
        "active_tab": "rooms",
    })
    
@login_required
@require_POST
def stay_record_payment(request, stay_id):
    stay = get_object_or_404(StaySession, id=stay_id)

    if stay.status != "active":
        messages.error(request, "Cannot record payment on a closed stay.")
        return redirect("stay_folio", stay_id=stay.id)

    amount_raw = request.POST.get("amount", "").strip()
    method = request.POST.get("method", "cash").strip()
    note = request.POST.get("note", "").strip()

    if method not in ("cash", "pos", "transfer"):
        method = "cash"

    try:
        amount = Decimal(amount_raw)
    except Exception:
        messages.error(request, "Enter a valid amount.")
        return redirect("stay_folio", stay_id=stay.id)

    if amount <= 0:
        messages.error(request, "Amount must be greater than zero.")
        return redirect("stay_folio", stay_id=stay.id)

    Payment.objects.create(
        stay_session=stay,
        amount=amount,
        method=method,
        note=note,
        recorded_by=request.user,
    )
    messages.success(request, f"Recorded {stay.hotel.currency_symbol}{amount} via {method.title()}.")
    return redirect("stay_folio", stay_id=stay.id)

    
    
# def stay_folio_view(request, stay_id):
#     stay = get_object_or_404(StaySession.objects.select_related("room", "hotel"), id=stay_id)
#     requests_qs = stay.requests.exclude(status="cancelled").order_by("created_at")
#     return render(request, "staff/folio.html", {
#         "stay": stay,
#         "room": stay.room,
#         "hotel": stay.hotel,
#         "requests": requests_qs,
#         "active_tab": "rooms",
#     })



@login_required
@require_POST
def stay_checkout_view(request, stay_id):
    stay = get_object_or_404(StaySession, id=stay_id)
    if stay.status != "active":
        messages.error(request, "That stay is already checked out.")
        return redirect("reception_grid")

    # Warn if there's still an unpaid balance (but still allow checkout)
    if stay.balance_due > 0:
        messages.warning(
            request,
            f"Checked out {stay.guest_name}, but balance of "
            f"{stay.hotel.currency_symbol}{stay.balance_due} is still unpaid.",
        )
    else:
        messages.success(request, f"Checked out {stay.guest_name} (Room {stay.room.room_number}).")

    stay.status = "checked_out"
    stay.checked_out_at = timezone.now()
    stay.save(update_fields=["status", "checked_out_at"])
    return redirect("reception_grid")


@login_required
def staff_history_view(request):
    stays = (
        StaySession.objects.select_related("room", "hotel")
        .order_by("-checked_in_at")
    )

    q = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "").strip()

    if q:
        stays = stays.filter(
            models.Q(guest_name__icontains=q) |
            models.Q(room__room_number__icontains=q)
        )
    if status_filter in ("active", "checked_out"):
        stays = stays.filter(status=status_filter)

    return render(request, "staff/history.html", {
        "stays": stays,
        "q": q,
        "status_filter": status_filter,
        "active_tab": "history",
    })
    
    
# @login_required
# @require_POST
# def stay_checkout_view(request, stay_id):
#     stay = get_object_or_404(StaySession, id=stay_id)
#     if stay.status != "active":
#         messages.error(request, "That stay is already checked out.")
#         return redirect("reception_grid")

#     stay.status = "checked_out"
#     stay.checked_out_at = timezone.now()
#     stay.save(update_fields=["status", "checked_out_at"])
#     messages.success(request, f"Checked out {stay.guest_name} (Room {stay.room.room_number}).")
#     return redirect("reception_grid")


# ---------- STAFF ORDER BOARD (Kitchen / Bar) ----------

def _order_columns():
    today = timezone.localdate()
    pending = (
        ServiceRequest.objects.filter(status="pending")
        .select_related("room", "stay_session").order_by("-created_at")
    )
    in_progress = (
        ServiceRequest.objects.filter(status="in_progress")
        .select_related("room", "stay_session").order_by("-created_at")
    )
    completed = (
        ServiceRequest.objects.filter(status="completed", created_at__date=today)
        .select_related("room", "stay_session").order_by("-created_at")
    )
    cancelled_today = (
        ServiceRequest.objects.filter(
            status="cancelled",
            cancelled_at__date=today,
        )
        .select_related("room", "stay_session")
        .order_by("-cancelled_at")
    )
    return pending, in_progress, completed, cancelled_today


@login_required
def staff_orders_board_view(request):
    pending, in_progress, completed, cancelled_today = _order_columns()
    latest_id = (
        ServiceRequest.objects.order_by("-created_at")
        .values_list("id", flat=True).first()
    )
    return render(request, "staff/orders_board.html", {
        "pending": pending,
        "in_progress": in_progress,
        "completed": completed,
        "cancelled_today": cancelled_today,
        "latest_request_id": str(latest_id) if latest_id else "",
        "active_tab": "orders",
    })


@login_required
def staff_orders_poll_partial(request):
    pending, in_progress, completed, cancelled_today = _order_columns()
    latest_id = (
        ServiceRequest.objects.order_by("-created_at")
        .values_list("id", flat=True).first()
    )
    return render(request, "staff/partials/orders_columns.html", {
        "pending": pending,
        "in_progress": in_progress,
        "completed": completed,
        "cancelled_today": cancelled_today,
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

    pending, in_progress, completed, cancelled_today = _order_columns()
    latest_id = (
        ServiceRequest.objects.order_by("-created_at")
        .values_list("id", flat=True).first()
    )
    return render(request, "staff/partials/orders_columns.html", {
        "pending": pending,
        "in_progress": in_progress,
        "completed": completed,
        "cancelled_today": cancelled_today,
        "latest_request_id": str(latest_id) if latest_id else "",
        "active_tab": "orders",
    })


# ---------- STAFF ACCOUNTS ----------

@login_required
@superuser_required
def staff_users_list(request):
    users = User.objects.all().order_by("-is_superuser", "username")
    return render(request, "staff/staff_list.html", {
        "users": users,
        "active_tab": "staff",
    })


@login_required
@superuser_required
@require_POST
def staff_users_add(request):
    username = request.POST.get("username", "").strip()
    password = request.POST.get("password", "")
    password2 = request.POST.get("password2", "")
    is_superuser = request.POST.get("is_superuser") == "on"

    if not username or len(password) < 6:
        messages.error(request, "Username required; password at least 6 characters.")
        return redirect("staff_users_list")

    if password != password2:
        messages.error(request, "Passwords don't match.")
        return redirect("staff_users_list")

    if User.objects.filter(username=username).exists():
        messages.error(request, f"Username '{username}' already exists.")
        return redirect("staff_users_list")

    if is_superuser:
        User.objects.create_superuser(username=username, email="", password=password)
    else:
        user = User.objects.create_user(username=username, email="", password=password)
        user.is_staff = True
        user.save()

    role = "admin" if is_superuser else "staff"
    messages.success(request, f"Created {role} user: {username}.")
    return redirect("staff_users_list")


@login_required
@superuser_required
@require_POST
def staff_users_delete(request, user_id):
    if request.user.id == user_id:
        messages.error(request, "You can't delete yourself.")
        return redirect("staff_users_list")

    target = get_object_or_404(User, id=user_id)

    if target.is_superuser and User.objects.filter(is_superuser=True).count() <= 1:
        messages.error(request, "Can't delete the last superuser.")
        return redirect("staff_users_list")

    username = target.username
    target.delete()
    messages.success(request, f"Deleted user: {username}.")
    return redirect("staff_users_list")



# ---------- STAFF MENU MANAGEMENT ----------

@login_required
def staff_menu_list(request):
    items = MenuItem.objects.select_related("hotel").order_by("category", "name")

    # All distinct categories for the filter dropdown (data-driven)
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

    hotel = Hotel.objects.first()
    all_categories = (
        Category.objects.filter(hotel=hotel).order_by("sort_order", "name")
        if hotel else Category.objects.none()
    )

    return render(request, "staff/menu_list.html", {
        "grouped": grouped,
        "hotel": hotel,
        "categories": categories,
        "all_categories": all_categories,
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
        if section not in ("food", "drinks", "services"):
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
        if section not in ("food", "drinks", "services"):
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
    "all_categories": Category.objects.filter(hotel=Hotel.objects.first()).order_by("sort_order", "name"),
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



# ---------- HOTEL SETTINGS ----------

@login_required
@superuser_required
def staff_settings(request):
    hotel = Hotel.objects.first()
    return render(request, "staff/settings.html", {
        "hotel": hotel,
        "active_tab": "settings",
    })


@login_required
@superuser_required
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
        alias_path = reverse("qr_alias_redirect", kwargs={"alias": room.qr_alias})
        full_url = request.build_absolute_uri(alias_path)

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
@superuser_required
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
@superuser_required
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
@superuser_required
@require_POST
def staff_rooms_toggle(request, room_id):
    room = get_object_or_404(Room, id=room_id)
    room.is_active = not room.is_active
    room.save(update_fields=["is_active"])
    state = "active" if room.is_active else "inactive"
    messages.success(request, f"Room {room.room_number} is now {state}.")
    return redirect("staff_rooms_list")


@login_required
@superuser_required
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








# ---------- QR REGENERATION ----------

@login_required
@superuser_required
@require_POST
def staff_rooms_regenerate_qr(request, room_id):
    room = get_object_or_404(Room, id=room_id)
    old = room.qr_token
    room.qr_token = generate_room_token()
    room.save(update_fields=["qr_token"])
    messages.success(
        request,
        f"New QR token generated for Room {room.room_number}. "
        # f"Printed QR cards still work — they point to /q/{room.qr_alias}/, "
        # f"which redirects to the new token.",
    )
    return redirect("staff_rooms_list")



# ---------- QR CODES (single-room print) ----------

@login_required
def reception_qr_single_view(request, room_id):
    room = get_object_or_404(Room.objects.select_related("hotel"), id=room_id)

    alias_path = reverse("qr_alias_redirect", kwargs={"alias": room.qr_alias})
    full_url = request.build_absolute_uri(alias_path)

    qr = segno.make(full_url, error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="svg", scale=10, border=2, xmldecl=False, svgns=True)
    svg_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    
    

    return render(request, "staff/qr_code_single.html", {
        "room": room,
        "hotel": room.hotel,
        "url": full_url,
        "qr_svg_b64": svg_b64,
        "active_tab": "qr",
    })



# ---------- DYNAMIC QR REDIRECT ----------

def qr_alias_redirect(request, alias):
    room = (
        Room.objects.select_related("hotel")
        .filter(qr_alias=alias, is_active=True)
        .first()
    )
    if room is None:
        raise Http404("QR not recognized")

    verify_path = reverse("guest_verify", kwargs={
        "hotel_slug": room.hotel.slug,
        "qr_token": room.qr_token,
    })
    return redirect(verify_path)




# ---------- GUEST VERIFY (last name check) ----------

VERIFY_LOCK_SECONDS = 30
VERIFY_MAX_ATTEMPTS = 5


def guest_verify_view(request, hotel_slug, qr_token):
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

    # Already verified for this stay -> go to hub
    if request.COOKIES.get(COOKIE_NAME) == str(stay.id):
        return redirect("guest_hub", hotel_slug=hotel_slug, qr_token=qr_token)

    if "verify_attempts" not in request.session:
        request.session["verify_attempts"] = 0
        request.session["verify_locked_at"] = 0

    attempts = request.session.get("verify_attempts", 0)
    locked_at = request.session.get("verify_locked_at", 0)

    if attempts >= VERIFY_MAX_ATTEMPTS and (time.time() - locked_at) < VERIFY_LOCK_SECONDS:
        remaining = int(VERIFY_LOCK_SECONDS - (time.time() - locked_at))
        return render(request, "guest/verify.html", {
            "room": room, "hotel": room.hotel, "stay": stay,
            "error": f"Too many attempts. Try again in {remaining} seconds.",
            "locked": True,
        })

    error = None

    if request.method == "POST":
        entered = request.POST.get("last_name", "").strip().lower()
        parts = stay.guest_name.strip().split()
        last_word = parts[-1].lower() if parts else ""

        if entered and entered == last_word:
            request.session["verify_attempts"] = 0
            request.session["verify_locked_at"] = 0
            response = redirect("guest_hub", hotel_slug=hotel_slug, qr_token=qr_token)
            response.set_cookie(
                COOKIE_NAME, str(stay.id),
                max_age=COOKIE_MAX_AGE,
                httponly=True, samesite="Lax",
            )
            return response
        else:
            attempts += 1
            request.session["verify_attempts"] = attempts
            if attempts >= VERIFY_MAX_ATTEMPTS:
                request.session["verify_locked_at"] = time.time()
            error = "Last name doesn't match the guest registered in this room. Please try again."

    return render(request, "guest/verify.html", {
        "room": room,
        "hotel": room.hotel,
        "stay": stay,
        "error": error,
    })
    
    
    
    
    
# ---------- CATEGORIES MANAGEMENT ----------



@login_required
def staff_categories_list(request):
    hotel = Hotel.objects.first()
    if hotel is None:
        messages.error(request, "No hotel configured.")
        return redirect("reception_grid")

    # Auto-seed from existing MenuItems if no categories exist yet
    if not Category.objects.filter(hotel=hotel).exists():
        existing = (
            MenuItem.objects.filter(hotel=hotel)
            .values_list("category", "section")
            .distinct()
        )
        for name, section in existing:
            if name:
                Category.objects.get_or_create(
                    hotel=hotel,
                    name=name,
                    defaults={"section": section, "sort_order": 0},
                )

    # Group categories by section, ordered
    cats = list(Category.objects.filter(hotel=hotel).order_by("section", "sort_order", "name"))

    grouped = {"food": [], "drinks": [], "services": []}
    for c in cats:
        grouped.setdefault(c.section, []).append(c)

    return render(request, "staff/categories_list.html", {
        "grouped": grouped,
        "hotel": hotel,
        # "active_tab": "menu",
        "active_tab": "categories",
    })


@login_required
@superuser_required
@require_POST
def staff_categories_add(request):
    hotel = Hotel.objects.first()
    name = request.POST.get("name", "").strip()
    section = request.POST.get("section", "food").strip()

    if not name:
        messages.error(request, "Category name is required.")
        return redirect("staff_categories_list")

    if section not in ("food", "drinks", "services"):
        section = "food"

    if Category.objects.filter(hotel=hotel, name__iexact=name).exists():
        messages.error(request, f"Category '{name}' already exists.")
        return redirect("staff_categories_list")

    last = Category.objects.filter(hotel=hotel, section=section).order_by("-sort_order").first()
    next_order = (last.sort_order + 1) if last else 0

    Category.objects.create(
        hotel=hotel, name=name, section=section, sort_order=next_order,
    )
    messages.success(request, f"Category '{name}' added.")
    return redirect("staff_categories_list")


@login_required
@superuser_required
def staff_categories_edit(request, cat_id):
    cat = get_object_or_404(Category, id=cat_id)

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        section = request.POST.get("section", "food").strip()
        if section not in ("food", "drinks", "services"):
            section = "food"

        if not name:
            messages.error(request, "Category name is required.")
            return redirect("staff_categories_list")

        # If the name changes, update MenuItems that used the old name
        old_name = cat.name
        cat.name = name
        cat.section = section
        cat.save()

        if old_name != name:
            MenuItem.objects.filter(hotel=cat.hotel, category=old_name).update(
                category=name, section=section
            )
        else:
            # section change only — update section on items too
            MenuItem.objects.filter(hotel=cat.hotel, category=name).update(section=section)

        messages.success(request, f"Category updated.")
        return redirect("staff_categories_list")

    return render(request, "staff/categories_edit.html", {
        "cat": cat,
        "active_tab": "categories",
    })


@login_required
@superuser_required
@require_POST
def staff_categories_delete(request, cat_id):
    cat = get_object_or_404(Category, id=cat_id)
    count = MenuItem.objects.filter(hotel=cat.hotel, category=cat.name).count()

    if count > 0:
        messages.error(
            request,
            f"Cannot delete '{cat.name}' — {count} menu item(s) use it. "
            f"Rename or reassign those items first.",
        )
        return redirect("staff_categories_list")

    name = cat.name
    cat.delete()
    messages.success(request, f"Category '{name}' deleted.")
    return redirect("staff_categories_list")


@login_required
@superuser_required
@require_POST
def staff_categories_move_up(request, cat_id):
    cat = get_object_or_404(Category, id=cat_id)
    siblings = list(
        Category.objects.filter(hotel=cat.hotel, section=cat.section)
        .order_by("sort_order", "name")
    )
    try:
        idx = siblings.index(cat)
    except ValueError:
        return redirect("staff_categories_list")
    if idx <= 0:
        return redirect("staff_categories_list")

    prev = siblings[idx - 1]
    prev.sort_order, cat.sort_order = cat.sort_order, prev.sort_order
    prev.save(update_fields=["sort_order"])
    cat.save(update_fields=["sort_order"])
    return redirect("staff_categories_list")


@login_required
@require_POST
def staff_categories_move_down(request, cat_id):
    cat = get_object_or_404(Category, id=cat_id)
    siblings = list(
        Category.objects.filter(hotel=cat.hotel, section=cat.section)
        .order_by("sort_order", "name")
    )
    try:
        idx = siblings.index(cat)
    except ValueError:
        return redirect("staff_categories_list")
    if idx >= len(siblings) - 1:
        return redirect("staff_categories_list")

    nxt = siblings[idx + 1]
    nxt.sort_order, cat.sort_order = cat.sort_order, nxt.sort_order
    nxt.save(update_fields=["sort_order"])
    cat.save(update_fields=["sort_order"])
    return redirect("staff_categories_list")    


# ---------- ORDER CANCELLATION (guest, pending only) ----------

@valid_room_session
def guest_cancel_order(request, hotel_slug, qr_token, req_id, room, stay, *args, **kwargs):
    if request.method != "POST":
        return redirect("guest_bill", hotel_slug=hotel_slug, qr_token=qr_token)

    req = get_object_or_404(ServiceRequest, id=req_id, stay_session=stay)

    if req.status == "pending":
        req.status = "cancelled"
        req.cancel_reason = "Cancelled by guest"
        req.cancelled_at = timezone.now()
        req.save(update_fields=["status", "cancel_reason", "cancelled_at"])
        messages.success(request, "Order cancelled.")
    elif req.status == "in_progress":
        messages.error(
            request,
            "Kitchen is already preparing this order. Please call reception to cancel.",
        )
    else:
        messages.error(request, "This order can no longer be cancelled.")

    return redirect("guest_bill", hotel_slug=hotel_slug, qr_token=qr_token) 


# ---------- ORDER CANCELLATION (staff) ----------

@login_required
@require_POST
def staff_cancel_order(request, req_id):
    req = get_object_or_404(ServiceRequest, id=req_id)

    if req.status not in ("pending", "in_progress"):
        messages.error(request, "Only pending or in-progress orders can be cancelled.")
        return redirect("staff_orders_board")

    reason = request.POST.get("reason", "").strip() or "Cancelled by staff"
    req.status = "cancelled"
    req.cancel_reason = reason
    req.cancelled_at = timezone.now()
    req.save(update_fields=["status", "cancel_reason", "cancelled_at"])
    messages.success(request, f"Order for Room {req.room.room_number} cancelled.")

    # Return to folio if it came from the folio, else board
    next_url = request.POST.get("next", "")
    if next_url == "folio":
        return redirect("stay_folio", stay_id=req.stay_session.id)
    return redirect("staff_orders_board")



# Staff cancel a single item from an order===========

@login_required
@require_POST
def staff_cancel_order_item(request, req_id, item_index):
    req = get_object_or_404(ServiceRequest, id=req_id)

    if req.status not in ("pending", "in_progress"):
        messages.error(request, "Only pending or in-progress orders can be modified.")
        return redirect("staff_orders_board")

    try:
        idx = int(item_index)
        if idx < 0 or idx >= len(req.items):
            raise IndexError
    except (ValueError, IndexError):
        messages.error(request, "Invalid item.")
        return redirect("staff_orders_board")

    removed = req.items.pop(idx)
    reason = request.POST.get("reason", "").strip() or "Item out of stock"

    if not req.items:
        # All items removed — cancel the whole order
        req.status = "cancelled"
        req.cancel_reason = reason
        req.cancelled_at = timezone.now()
        req.save(update_fields=["items", "status", "cancel_reason", "cancelled_at"])
        messages.success(request, f"All items cancelled — order voided.")
    else:
        req.save(update_fields=["items"])
        req.recalculate_total_from_items()
        messages.success(request, f"Cancelled {removed.get('name')} from the order.")

    next_url = request.POST.get("next", "")
    if next_url == "folio":
        return redirect("stay_folio", stay_id=req.stay_session.id)
    return redirect("staff_orders_board")   




# ---------- GUEST BILL PARTIAL (HTMX auto-refresh) ----------

@valid_room_session
def guest_bill_partial(request, hotel_slug, qr_token, room, stay, *args, **kwargs):
    requests_qs = stay.requests.order_by("-created_at")
    return render(request, "guest/partials/bill_body.html", {
        "room": room,
        "hotel": room.hotel,
        "stay": stay,
        "requests": requests_qs,
    })
    
    
    
# ====================================================================================================
# ======================================================================================================



