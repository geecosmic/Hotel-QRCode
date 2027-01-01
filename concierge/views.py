
import base64
import io
import json
import uuid
from datetime import timedelta
from decimal import Decimal

import segno
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import models, transaction
# from core.decorators import valid_room_session, COOKIE_NAME, COOKIE_MAX_AGE, superuser_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

import csv
from core.decorators import (COOKIE_MAX_AGE, COOKIE_NAME, superuser_required,
                             valid_room_session)
from core.models import Category, Hotel, MenuItem, Payment, Room, StaffProfile, StaySession
from core.tenancy import can_access, hotel_url
from .models import OrderAudit, ServiceRequest, generate_order_number

from core.taxes import tax_summary


def _parse_money(raw):
    """Return a sane, non-negative 2dp Decimal, or None (rejects NaN, Infinity, huge)."""
    try:
        value = Decimal(raw)
        if value.is_finite() and 0 <= value < Decimal("10000000"):
            return value.quantize(Decimal("0.01"))
    except (ArithmeticError, ValueError, TypeError):
        pass
    return None


# ---------- GUEST PORTAL ----------

@valid_room_session
def guest_hub_view(request, qr_token, room, stay, *args, **kwargs):
    return render(request, "guest/hub.html", {
        "room": room,
        "hotel": room.hotel,
        "stay": stay,
    })


@valid_room_session
def guest_bill_view(request, qr_token, room, stay, *args, **kwargs):
    requests_qs = stay.requests.order_by("-created_at")
    return render(request, "guest/bill.html", {
        "room": room,
        "hotel": room.hotel,
        "stay": stay,
        "requests": requests_qs,
    })



@valid_room_session
def guest_menu_view(request, qr_token, room, stay, *args, **kwargs):
    section = kwargs.get("section", "food")

    # ---- POST: Place Order ----
    if request.method == "POST":
        try:
            raw_items = json.loads(request.POST.get("items_json", "[]"))
        except json.JSONDecodeError:
            raw_items = []

        validated = []
        total = Decimal("0")

        if not isinstance(raw_items, list):
            raw_items = []

        for line in raw_items[:100]:
            try:
                item_id = uuid.UUID(str(line["id"]))
                qty = min(int(line["qty"]), 50)
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            if qty < 1:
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
            order_number = generate_order_number(room.hotel)
            ServiceRequest.objects.create(
                hotel=room.hotel,
                room=room,
                stay_session=stay,
                order_number=order_number,
                items=validated,
                total_amount=total,
                special_instructions=request.POST.get("special_instructions", "").strip(),
            )
            messages.success(request, "Request sent! We'll take care of it." if section == "services"
                             else "Order placed! It's on its way.")
            return redirect("guest_hub", qr_token=qr_token)

        messages.error(request, "Your cart was empty or invalid. Please try again.")
        return redirect("guest_hub", qr_token=qr_token)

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
    
    
    




# ---------- RECEPTION ----------

@login_required
def reception_grid_view(request):
    rooms = Room.objects.filter(hotel=request.hotel).select_related("hotel").order_by("room_number")

    room_data = []
    for r in rooms:
        room_data.append({"room": r, "stay": r.active_stay})

    # Counts for the filter pills
    total_rooms = len(room_data)
    occupied_count = sum(1 for e in room_data if e["stay"] is not None)
    vacant_count = sum(1 for e in room_data if e["stay"] is None and e["room"].status == "available")
    
    # vacant_count = sum(1 for e in room_data if e["stay"] is None)
    # occupied_count = total_rooms - vacant_count

    # Filter from querystring
    filter_status = request.GET.get("status", "all").strip()
    if filter_status == "vacant":
        room_data = [e for e in room_data if e["stay"] is None and e["room"].status == "available"]
        
        # room_data = [e for e in room_data if e["stay"] is None]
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
    room = get_object_or_404(Room, hotel=request.hotel, id=room_id)
    if room.active_stay is not None:
        messages.error(request, f"Room {room.room_number} already has a guest checked in.")
        return redirect("reception_grid")
    
    
    if room.status != "available":
        messages.error(request, f"Room {room.room_number} is not ready: {room.get_status_display()}.")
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
        StaySession.objects.select_related("room", "hotel"), hotel=request.hotel, id=stay_id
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
    stay = get_object_or_404(StaySession, hotel=request.hotel, id=stay_id)

    if stay.status != "active" and stay.balance_due <= 0:
        messages.error(request, "This stay is closed and fully paid.")
        return redirect("stay_folio", stay_id=stay.id)

    amount_raw = request.POST.get("amount", "").strip()
    method = request.POST.get("method", "cash").strip()
    note = request.POST.get("note", "").strip()

    if method not in ("cash", "pos", "transfer"):
        method = "cash"

    amount = _parse_money(amount_raw)
    if amount is None:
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
#     stay = get_object_or_404(StaySession.objects.select_related("room", "hotel"), hotel=request.hotel, id=stay_id)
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
    stay = get_object_or_404(StaySession, hotel=request.hotel, id=stay_id)
    if stay.status != "active":
        messages.error(request, "That stay is already checked out.")
        return redirect("reception_grid")

    if stay.requests.filter(status__in=["pending", "in_progress", "ready"]).exists():
        messages.error(request, "Complete or cancel this guest's open orders before checkout.")
        return redirect("stay_folio", stay_id=stay.id)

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
    
    if stay.room.status == "available":
        stay.room.status = "cleaning"
        stay.room.save(update_fields=["status"])
    return redirect("reception_grid")



def _filtered_stays(request):
    stays = (
        StaySession.objects.filter(hotel=request.hotel).select_related("room", "hotel")
        .order_by("-checked_in_at")
    )

    q = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "").strip()
    date_from = request.GET.get("from", "").strip()
    date_to = request.GET.get("to", "").strip()

    if q:
        stays = stays.filter(
            models.Q(guest_name__icontains=q) |
            models.Q(room__room_number__icontains=q)
        )
    if status_filter in ("active", "checked_out"):
        stays = stays.filter(status=status_filter)
    if date_from:
        stays = stays.filter(checked_in_at__date__gte=date_from)
    if date_to:
        stays = stays.filter(checked_in_at__date__lte=date_to)

    return stays, q, status_filter, date_from, date_to


@login_required
def staff_history_view(request):
    stays, q, status_filter, date_from, date_to = _filtered_stays(request)

    return render(request, "staff/history.html", {
        "stays": stays,
        "q": q,
        "status_filter": status_filter,
        "date_from": date_from,
        "date_to": date_to,
        "active_tab": "history",
    })
# @login_required
# def staff_history_view(request):
#     stays = (
#         StaySession.objects.filter(hotel=request.hotel).select_related("room", "hotel")
#         .order_by("-checked_in_at")
#     )

#     q = request.GET.get("q", "").strip()
#     status_filter = request.GET.get("status", "").strip()

#     if q:
#         stays = stays.filter(
#             models.Q(guest_name__icontains=q) |
#             models.Q(room__room_number__icontains=q)
#         )
#     if status_filter in ("active", "checked_out"):
#         stays = stays.filter(status=status_filter)

#     return render(request, "staff/history.html", {
#         "stays": stays,
#         "q": q,
#         "status_filter": status_filter,
#         "active_tab": "history",
#     })
    


@login_required
@superuser_required
def staff_history_export(request):
    stays = (
        StaySession.objects.filter(hotel=request.hotel).select_related("room", "hotel")
        .order_by("-checked_in_at")
    )

    q = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "").strip()
    date_from = request.GET.get("from", "").strip()
    date_to = request.GET.get("to", "").strip()

    if q:
        stays = stays.filter(
            models.Q(guest_name__icontains=q) |
            models.Q(room__room_number__icontains=q)
        )
    if status_filter in ("active", "checked_out"):
        stays = stays.filter(status=status_filter)
    if date_from:
        stays = stays.filter(checked_in_at__date__gte=date_from)
    if date_to:
        stays = stays.filter(checked_in_at__date__lte=date_to)

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        f'attachment; filename="stay-history-{timezone.localdate()}.csv"'
    )

    writer = csv.writer(response)
    writer.writerow([
        "Room", "Guest", "Check-in", "Check-out",
        "Total Billed", "Total Paid", "Balance Due", "Status",
    ])

    for s in stays:
        writer.writerow([
            s.room.room_number,
            s.guest_name,
            s.checked_in_at.strftime("%Y-%m-%d %H:%M"),
            s.checked_out_at.strftime("%Y-%m-%d %H:%M") if s.checked_out_at else "",
            s.total_billed,
            s.total_paid,
            s.balance_due,
            s.get_status_display(),
        ])

    return response
    
    


# ---------- STAFF ORDER BOARD (Kitchen / Bar) ----------

def _order_columns(hotel):
    today = timezone.localdate()
    pending = (
        ServiceRequest.objects.filter(hotel=hotel, status="pending")
        .select_related("room", "stay_session").order_by("-created_at")
    )
    in_progress = (
        ServiceRequest.objects.filter(hotel=hotel, status="in_progress")
        .select_related("room", "stay_session").order_by("-created_at")
    )
    ready = (
        ServiceRequest.objects.filter(hotel=hotel, status="ready")
        .select_related("room", "stay_session").order_by("-created_at")
    )
    completed = (
        ServiceRequest.objects.filter(
            hotel=hotel,
            status__in=["delivered", "completed"],
            created_at__date=today,
        )
        .select_related("room", "stay_session").order_by("-created_at")
    )
    cancelled_today = (
        ServiceRequest.objects.filter(
            hotel=hotel,
            status="cancelled",
            cancelled_at__date=today,
        )
        .select_related("room", "stay_session")
        .order_by("-cancelled_at")
    )
    return pending, in_progress, ready, completed, cancelled_today


@login_required
def staff_orders_board_view(request):
    pending, in_progress, ready, completed, cancelled_today = _order_columns(request.hotel)
    latest_id = (
        ServiceRequest.objects.filter(hotel=request.hotel).order_by("-created_at")
        .values_list("id", flat=True).first()
    )
    return render(request, "staff/orders_board.html", {
        "pending": pending,
        "in_progress": in_progress,
        "ready": ready,
        "completed": completed,
        "cancelled_today": cancelled_today,
        "latest_request_id": str(latest_id) if latest_id else "",
        "active_tab": "orders",
        "hotel": request.hotel,
    })


@login_required
def staff_orders_poll_partial(request):
    pending, in_progress, ready, completed, cancelled_today = _order_columns(request.hotel)
    latest_id = (
        ServiceRequest.objects.filter(hotel=request.hotel).order_by("-created_at")
        .values_list("id", flat=True).first()
    )
    return render(request, "staff/partials/orders_columns.html", {
        "pending": pending,
        "in_progress": in_progress,
        "ready": ready,
        "completed": completed,
        "cancelled_today": cancelled_today,
        "latest_request_id": str(latest_id) if latest_id else "",
        "active_tab": "orders",
    })


@login_required
@require_POST
def advance_request_status(request, req_id):
    req = get_object_or_404(ServiceRequest, hotel=request.hotel, id=req_id)
    next_status = {"pending": "in_progress", "in_progress": "ready", "ready": "delivered"}
    # delivered / completed / cancelled go no further
    if req.status in next_status:
        req.status = next_status[req.status]
        req.handled_by = request.user  # record who handled it
        req.save(update_fields=["status", "handled_by", "updated_at"])

    pending, in_progress, ready, completed, cancelled_today = _order_columns(request.hotel)
    latest_id = (
        ServiceRequest.objects.filter(hotel=request.hotel).order_by("-created_at")
        .values_list("id", flat=True).first()
    )
    return render(request, "staff/partials/orders_columns.html", {
        "pending": pending,
        "in_progress": in_progress,
        "ready": ready,
        "completed": completed,
        "cancelled_today": cancelled_today,
        "latest_request_id": str(latest_id) if latest_id else "",
        "active_tab": "orders",
    })


# ---------- STAFF ACCOUNTS ----------

@login_required
@superuser_required
def staff_users_list(request):
    users = (User.objects.filter(staff_profile__hotel=request.hotel)
             .select_related("staff_profile").order_by("-staff_profile__is_manager", "username"))
    return render(request, "staff/staff_list.html", {"users": users, "active_tab": "staff"})


@login_required
@superuser_required
@require_POST
def staff_users_add(request):
    username = request.POST.get("username", "").strip()
    password = request.POST.get("password", "")
    manager = request.POST.get("is_superuser") == "on"  # the form's "admin" box

    if not username or len(password) < 6:
        messages.error(request, "Username required; password at least 6 characters.")
    elif password != request.POST.get("password2", ""):
        messages.error(request, "Passwords don't match.")
    elif User.objects.filter(username__iexact=username).exists():
        messages.error(request, f"Username '{username}' is taken. Try adding the hotel name.")
    else:
        with transaction.atomic():
            user = User.objects.create_user(username=username, password=password)
            StaffProfile.objects.create(user=user, hotel=request.hotel, is_manager=manager)
        messages.success(request, f"Created {'manager' if manager else 'staff'} user: {username}.")
    return redirect("staff_users_list")


@login_required
@superuser_required
@require_POST
def staff_users_delete(request, user_id):
    if request.user.id == user_id:
        messages.error(request, "You can't delete yourself.")
        return redirect("staff_users_list")
    target = get_object_or_404(User, id=user_id, staff_profile__hotel=request.hotel,
                               is_superuser=False)
    username = target.username
    target.delete()
    messages.success(request, f"Deleted user: {username}.")
    return redirect("staff_users_list")


@login_required
def staff_menu_list(request):
    items = MenuItem.objects.filter(hotel=request.hotel).order_by("category", "name")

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

    hotel = request.hotel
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
        hotel = request.hotel
        if hotel is None:
            messages.error(request, "No hotel configured. Add one in admin first.")
            return _menu_redirect(back_category)

        if not name or not category or not price:
            messages.error(request, "Name, category, and price are required.")
            return _menu_redirect(back_category)

        price_dec = _parse_money(price)
        if price_dec is None:
            messages.error(request, "Price must be a valid positive number.")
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
        return redirect(f"{reverse('staff_menu_list')}?{urlencode({'category': back_category})}")
    return redirect("staff_menu_list")


@login_required
@superuser_required
def staff_menu_edit(request, item_id):
    item = get_object_or_404(MenuItem, hotel=request.hotel, id=item_id)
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

        price_dec = _parse_money(price)
        if price_dec is None:
            messages.error(request, "Price must be a valid positive number.")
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
    "all_categories": Category.objects.filter(hotel=request.hotel).order_by("sort_order", "name"),
    "active_tab": "menu",
})


@login_required
@require_POST
def staff_menu_toggle(request, item_id):
    item = get_object_or_404(MenuItem, hotel=request.hotel, id=item_id)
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
    hotel = request.hotel
    return render(request, "staff/settings.html", {
        "hotel": hotel,
        "active_tab": "settings",
    })


@login_required
@superuser_required
@require_POST
def staff_settings_save(request):
    hotel = request.hotel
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

    chime = request.POST.get("chime")
    if chime in dict(Hotel.CHIME_CHOICES):
        hotel.chime = chime

    # ── Logo upload ─────────────────────────────────────
    if "logo" in request.FILES:
        hotel.logo = request.FILES["logo"]
    # ────────────────────────────────────────────────────

    hotel.save()

    messages.success(request, "Hotel settings updated.")
    return redirect("staff_settings")



# @login_required
# @superuser_required
# @require_POST
# def staff_settings_save(request):
#     hotel = request.hotel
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
    
#     chime = request.POST.get("chime")
#     if chime in dict(Hotel.CHIME_CHOICES):
#         hotel.chime = chime
    
#     hotel.save()

#     messages.success(request, "Hotel settings updated.")
#     return redirect("staff_settings")


# ---------- QR CODES (stub — Part 14 will replace with real page) ----------

# # ---------- QR CODE PRINT PAGE ----------


# ---------- QR CODE PRINT PAGE ----------

@login_required
def reception_qr_codes_view(request):
    rooms = Room.objects.filter(hotel=request.hotel).select_related("hotel").order_by("room_number")
    hotel = request.hotel

    # ── CHANGE 1 ─────────────────────────────────────────────
    # Pin the QR host to a fixed alias from settings, so the
    # printed QR never depends on how this page was accessed
    # (localhost, raw IP, mDNS name, etc.). Falls back to the
    # current request host if the setting is not configured.
    cards = []

    for room in rooms:
        alias_path = f"/q/{room.qr_alias}/"

        # ── CHANGE 2 ─────────────────────────────────────────
        # Was: full_url = hotel_url(request.hotel, alias_path)
        # Now: always use the pinned alias host.
        full_url = hotel_url(request.hotel, alias_path)
        # ─────────────────────────────────────────────────────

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
    
    

# @login_required
# def reception_qr_codes_view(request):
#     rooms = Room.objects.filter(hotel=request.hotel).select_related("hotel").order_by("room_number")
#     hotel = request.hotel

#     cards = []
    
#     for room in rooms:
#         alias_path = f"/q/{room.qr_alias}/"
#         full_url = hotel_url(request.hotel, alias_path)

#         qr = segno.make(full_url, error="m")
#         buf = io.BytesIO()
#         qr.save(buf, kind="svg", scale=6, border=2, xmldecl=False, svgns=True)
#         svg_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

#         cards.append({
#             "room": room,
#             "url": full_url,
#             "qr_svg_b64": svg_b64,
#         })
    
        

#     return render(request, "staff/qr_codes.html", {
#         "cards": cards,
#         "hotel": hotel,
#         "active_tab": "qr",
#     })


# ---------- STAFF ROOM MANAGEMENT ----------

@login_required
def staff_rooms_list(request):
    rooms = Room.objects.filter(hotel=request.hotel).select_related("hotel").order_by("room_number")
    hotel = request.hotel
    return render(request, "staff/rooms_manage_list.html", {
        "rooms": rooms,
        "hotel": hotel,
        "active_tab": "rooms",
    })


@login_required
@superuser_required
@require_POST
def staff_rooms_add(request):
    hotel = request.hotel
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
    room = get_object_or_404(Room, hotel=request.hotel, id=room_id)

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
    room = get_object_or_404(Room, hotel=request.hotel, id=room_id)
    room.is_active = not room.is_active
    room.save(update_fields=["is_active"])
    state = "active" if room.is_active else "inactive"
    messages.success(request, f"Room {room.room_number} is now {state}.")
    return redirect("staff_rooms_list")


@login_required
@superuser_required
@require_POST
def staff_rooms_delete(request, room_id):
    room = get_object_or_404(Room, hotel=request.hotel, id=room_id)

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








# ---------- QR CODES (single-room print) ----------

@login_required
def reception_qr_single_view(request, room_id):
    room = get_object_or_404(Room.objects.select_related("hotel"), hotel=request.hotel, id=room_id)

    alias_path = f"/q/{room.qr_alias}/"
    full_url = hotel_url(request.hotel, alias_path)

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

    if request.hotel is not None and room.hotel != request.hotel:
        raise Http404("QR not recognized")
    if not room.hotel.is_active:
        raise Http404("QR not recognized")

    verify_path = f"/r/{room.qr_token}/verify/"
    return redirect(hotel_url(room.hotel, verify_path))




# ---------- GUEST VERIFY (last name check) ----------

VERIFY_LOCK_SECONDS = 300
VERIFY_MAX_ATTEMPTS = 5


def guest_verify_view(request, qr_token):
    room = (
        Room.objects.select_related("hotel")
        .filter(hotel=request.hotel, qr_token=qr_token, is_active=True)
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
        return redirect("guest_hub", qr_token=qr_token)

    # Server-side counter: clearing cookies does not reset it.
    attempts_key = f"verify:{stay.id}:{request.META.get('REMOTE_ADDR', '')}"

    if cache.get(attempts_key, 0) >= VERIFY_MAX_ATTEMPTS:
        return render(request, "guest/verify.html", {
            "room": room, "hotel": room.hotel, "stay": stay,
            "error": f"Too many attempts. Try again in {VERIFY_LOCK_SECONDS // 60} minutes.",
            "locked": True,
        })

    error = None

    if request.method == "POST":
        entered = request.POST.get("last_name", "").strip().lower()
        parts = stay.guest_name.strip().split()
        last_word = parts[-1].lower() if parts else ""

        if entered and entered == last_word:
            cache.delete(attempts_key)
            response = redirect("guest_hub", qr_token=qr_token)
            response.set_cookie(
                COOKIE_NAME, str(stay.id),
                max_age=COOKIE_MAX_AGE,
                httponly=True, samesite="Lax",
            )
            return response
        else:
            cache.set(attempts_key, cache.get(attempts_key, 0) + 1, VERIFY_LOCK_SECONDS)
            error = "Last name doesn't match the guest registered in this room. Please try again."

    return render(request, "guest/verify.html", {
        "room": room,
        "hotel": room.hotel,
        "stay": stay,
        "error": error,
    })
    
    
    
    
    
# ---------- CATEGORIES MANAGEMENT ----------

# @login_required
# def staff_categories_list(request):
#     hotel = request.hotel
#     if hotel is None:
#         messages.error(request, "No hotel configured.")
#         return redirect("reception_grid")

#     # Add a Category for any menu item category that doesn't have one yet
#     known = {n.lower() for n in Category.objects.filter(hotel=hotel).values_list("name", flat=True)}
#     used = MenuItem.objects.filter(hotel=hotel).values_list("category", "section").distinct()

#     for name, section in used:
#         if name and name.lower() not in known:
#             last = Category.objects.filter(hotel=hotel, section=section).order_by("-sort_order").first()
#             Category.objects.create(
#                 hotel=hotel, name=name, section=section,
#                 sort_order=last.sort_order + 1 if last else 0,
#             )
#             known.add(name.lower())

#     # Group categories by section, ordered
#     cats = list(Category.objects.filter(hotel=hotel).order_by("section", "sort_order", "name"))

#     grouped = {"food": [], "drinks": [], "services": []}
#     for c in cats:
#         grouped.setdefault(c.section, []).append(c)

#     return render(request, "staff/categories_list.html", {
#         "grouped": grouped,
#         "hotel": hotel,
#         # "active_tab": "menu",
#         "active_tab": "categories",
#     })




@login_required
def staff_categories_list(request):
    hotel = request.hotel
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
    hotel = request.hotel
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
    cat = get_object_or_404(Category, hotel=request.hotel, id=cat_id)

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        section = request.POST.get("section", "food").strip()
        if section not in ("food", "drinks", "services"):
            section = "food"

        if not name:
            messages.error(request, "Category name is required.")
            return redirect("staff_categories_list")

        if Category.objects.filter(hotel=cat.hotel, name__iexact=name).exclude(id=cat.id).exists():
            messages.error(request, f"Category '{name}' already exists.")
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
    cat = get_object_or_404(Category, hotel=request.hotel, id=cat_id)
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


def _move_category(request, cat_id, step):
    cat = get_object_or_404(Category, hotel=request.hotel, id=cat_id)
    siblings = list(
        Category.objects.filter(hotel=cat.hotel, section=cat.section)
        .order_by("sort_order", "name")
    )
    idx = siblings.index(cat)
    new = idx + step
    if 0 <= new < len(siblings):
        siblings[idx], siblings[new] = siblings[new], siblings[idx]
        for order, c in enumerate(siblings):
            c.sort_order = order
        Category.objects.bulk_update(siblings, ["sort_order"])
    return redirect("staff_categories_list")


@login_required
@superuser_required
@require_POST
def staff_categories_move_up(request, cat_id):
    return _move_category(request, cat_id, -1)


@login_required
@superuser_required
@require_POST
def staff_categories_move_down(request, cat_id):
    return _move_category(request, cat_id, 1)


# ---------- ORDER CANCELLATION (guest, pending only) ----------

@valid_room_session
def guest_cancel_order(request, qr_token, req_id, room, stay, *args, **kwargs):
    if request.method != "POST":
        return redirect("guest_bill", qr_token=qr_token)

    req = get_object_or_404(ServiceRequest, hotel=request.hotel, id=req_id, stay_session=stay)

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

    return redirect("guest_bill", qr_token=qr_token) 


# ---------- ORDER CANCELLATION (staff) ----------

@login_required
@require_POST
def staff_cancel_order(request, req_id):
    req = get_object_or_404(ServiceRequest, hotel=request.hotel, id=req_id)

    if req.status not in ("pending", "in_progress","ready"):
        messages.error(request, "Only pending, in-progress, or ready orders can be cancelled.")
        return redirect("staff_orders_board")

    reason = request.POST.get("reason", "").strip() or "Cancelled by staff"
    req.status = "cancelled"
    req.cancel_reason = reason
    req.cancelled_at = timezone.now()
    req.handled_by = request.user
    req.save(update_fields=["status", "cancel_reason", "cancelled_at", "handled_by"])
    
    OrderAudit.objects.create(order=req, action="Cancelled", amount=req.total_amount,
                            reason=reason[:200], user=request.user)

    
    messages.success(request, f"Order for Room {req.room.room_number} cancelled.")

    # Return to folio if it came from the folio, else board
    next_url = request.POST.get("next", "")
    if next_url == "folio":
        return redirect("stay_folio", stay_id=req.stay_session.id)
    return redirect("staff_orders_board")



# Staff cancel a single item from an order====

@login_required
@require_POST
def staff_cancel_order_item(request, req_id, item_index):
    req = get_object_or_404(ServiceRequest, hotel=request.hotel, id=req_id)

    if req.status not in ("pending", "in_progress","ready"):
        messages.error(request, "Only pending, in-progress, or ready orders can be modified.")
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

    OrderAudit.objects.create(
        order=req, action="Item removed", user=request.user, reason=reason[:200],
        detail=f"{removed.get('qty')} x {removed.get('name')}",
        amount=Decimal(str(removed.get("price", 0))) * int(removed.get("qty", 1)),
    )
    
    if not req.items:
        # All items removed — cancel the whole order
        req.status = "cancelled"
        req.cancel_reason = reason
        req.cancelled_at = timezone.now()
        req.handled_by = request.user
        req.save(update_fields=["items", "status", "cancel_reason", "cancelled_at", "handled_by"])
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
def guest_bill_partial(request, qr_token, room, stay, *args, **kwargs):
    requests_qs = stay.requests.order_by("-created_at")
    return render(request, "guest/partials/bill_body.html", {
        "room": room,
        "hotel": room.hotel,
        "stay": stay,
        "requests": requests_qs,
    })
    
    
    
# ==
# ====


# ---------- REPORTS ----------

@login_required
@superuser_required
def staff_reports(request):
    days = {"1": 1, "7": 7, "30": 30}.get(request.GET.get("days"), 7)
    start = timezone.localdate() - timedelta(days=days - 1)
    orders = ServiceRequest.objects.filter(hotel=request.hotel, created_at__date__gte=start).exclude(status="cancelled")
    payments = Payment.objects.filter(hotel=request.hotel, created_at__date__gte=start)

    top = {}
    for order in orders:
        for line in order.items:
            row = top.setdefault(line["name"], {"name": line["name"], "qty": 0, "total": Decimal("0")})
            row["qty"] += int(line["qty"])
            row["total"] += Decimal(line["price"]) * int(line["qty"])

    by_method = dict(payments.order_by().values_list("method").annotate(models.Sum("amount")))
    owing = [s for s in StaySession.objects.filter(hotel=request.hotel).select_related("room") if s.balance_due > 0]

    return render(request, "staff/reports.html", {
        "hotel": request.hotel,
        "days": days,
        "order_count": orders.count(),
        "sales": orders.aggregate(t=models.Sum("total_amount"))["t"] or 0,
        "collected": sum(by_method.values(), Decimal("0")),
        "by_method": [(label, by_method.get(key, 0)) for key, label in Payment.METHOD_CHOICES],
        "top_items": sorted(top.values(), key=lambda r: -r["qty"])[:10],
        "audit": OrderAudit.objects.filter(hotel=request.hotel, created_at__date__gte=start)
            .select_related("order__room", "user"),
        "owing": owing,
        "taxes": tax_summary(request.hotel, start),
        "active_tab": "reports",
    })



# ---------- LOGIN WITH RATE LIMITING ----------

from django.contrib.auth import authenticate, login as auth_login
from django.core.cache import cache
from django.contrib.auth.forms import AuthenticationForm
from django.views.decorators.http import require_http_methods


LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCK_MINUTES = 15



from django.conf import settings
from django.contrib.auth import authenticate, login as auth_login
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

@sensitive_post_parameters("password")
@csrf_protect
@require_http_methods(["GET", "POST"])
def rate_limited_login(request):
    error_message = None

    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""

        # Use REMOTE_ADDR directly unless configured behind a trusted proxy
        client_ip = request.META.get("REMOTE_ADDR", "unknown")
        client_ip = request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR", "unknown")

        ip_key = f"login_attempts:ip:{request.hotel.slug}:{client_ip}"
        user_key = f"login_attempts:user:{username.lower()}"

        ip_attempts = cache.get(ip_key, 0)
        user_attempts = cache.get(user_key, 0)

        if ip_attempts >= LOGIN_MAX_ATTEMPTS * 3 or user_attempts >= LOGIN_MAX_ATTEMPTS:
            error_message = (
                f"Too many failed attempts. Try again in {LOGIN_LOCK_MINUTES} minutes."
            )
        else:
            user = authenticate(request, username=username, password=password)
            if user is not None and user.is_active and can_access(user, request.hotel):
                cache.delete_many([ip_key, user_key])
                auth_login(request, user)

                # Safely validate the redirect target
                next_url = request.POST.get("next") or request.GET.get("next")
                if not next_url or not url_has_allowed_host_and_scheme(
                    url=next_url,
                    allowed_hosts={request.get_host()},
                    require_https=request.is_secure(),
                ):
                    next_url = "reception_grid"

                return redirect(next_url)
            else:
                timeout = LOGIN_LOCK_MINUTES * 60
                # Initialize keys atomically if missing, then increment
                cache.add(ip_key, 0, timeout=timeout)
                cache.add(user_key, 0, timeout=timeout)
                cache.incr(ip_key)
                cache.incr(user_key)
                error_message = "Wrong username or password."

    return render(
        request,
        "staff/login.html",
        {
            "error_message": error_message,
            "next": request.GET.get("next", ""),
        },
    )

@login_required
def staff_new_order(request, stay_id):
    """Reception enters an order for a guest who phoned or walked in."""
    stay = get_object_or_404(StaySession, hotel=request.hotel, id=stay_id, status="active")
    items = MenuItem.objects.filter(hotel=stay.hotel, is_available=True).order_by(
        "section", "category", "name")

    if request.method == "POST":
        lines, total = [], Decimal("0")
        for item in items:
            try:
                qty = min(int(request.POST.get(f"qty_{item.id}") or 0), 50)
            except ValueError:
                continue
            if qty > 0:
                lines.append({"id": str(item.id), "name": item.name,
                              "qty": qty, "price": str(item.price)})
                total += item.price * qty

        if lines:
            note = request.POST.get("special_instructions", "").strip()
            ServiceRequest.objects.create(
                hotel=stay.hotel, room=stay.room, stay_session=stay,
                order_number=generate_order_number(stay.hotel),
                items=lines, total_amount=total, handled_by=request.user,
                special_instructions=f"[Entered by {request.user.username}] {note}".strip(),
            )
            messages.success(request, "Order added.")
            return redirect("stay_folio", stay_id=stay.id)

        messages.error(request, "Enter a quantity for at least one item.")

    return render(request, "staff/new_order.html", {
        "stay": stay, "items": items, "hotel": stay.hotel, "active_tab": "orders",
    })
    
    
 


@login_required
@superuser_required
def staff_onboard_hotel(request):
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        slug = request.POST.get("slug", "").strip().lower()
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        if not name or not slug or not username or not password:
            messages.error(request, "All fields are required.")
        elif len(password) < 6:
            messages.error(request, "Password must be at least 6 characters.")
        elif Hotel.objects.filter(slug=slug).exists():
            messages.error(request, f"Hotel slug '{slug}' is already taken.")
        elif User.objects.filter(username__iexact=username).exists():
            messages.error(request, f"Username '{username}' is already taken.")
        else:
            with transaction.atomic():
                hotel = Hotel.objects.create(
                    name=name,
                    slug=slug,
                    is_active=True,
                )
                user = User.objects.create_user(
                    username=username,
                    password=password,
                )
                StaffProfile.objects.create(
                    user=user,
                    hotel=hotel,
                    is_manager=True,
                )
            messages.success(
                request,
                f"Hotel '{hotel.name}' created! Manager '{username}' can now log in."
            )
            return redirect("staff_onboard_hotel")

    return render(request, "staff/onboard_hotel.html", {
        "active_tab": "onboard",
        "hotels": Hotel.objects.all().order_by("-created_at"),
    })   
    

# @require_http_methods(["GET", "POST"])
# def rate_limited_login(request):
#     """
#     Replacement for Django's default LoginView.
#     Blocks after LOGIN_MAX_ATTEMPTS failed attempts for LOGIN_LOCK_MINUTES minutes
#     per (IP + username) combination.
#     """
#     error_message = None

#     if request.method == "POST":
#         username = (request.POST.get("username") or "").strip()
#         password = request.POST.get("password") or ""

#         # Build a cache key from the client IP + username
#         client_ip = (
#             request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[-1].strip()  # changed
#             or request.META.get("REMOTE_ADDR", "unknown")
#         )
#         cache_key = f"login_attempts:{client_ip}:{username.lower()}"

#         attempts = cache.get(cache_key, 0)

#         if attempts >= LOGIN_MAX_ATTEMPTS:
#             error_message = (
#                 f"Too many failed attempts. Try again in {LOGIN_LOCK_MINUTES} minutes."
#             )
#         else:
#             user = authenticate(request, username=username, password=password)
#             if user is not None and user.is_active and can_access(user, request.hotel):
#                 # Success → log in + clear attempts
#                 cache.delete(cache_key)
#                 auth_login(request, user)
#                 # changed: only follow "next" if it stays on this site
#                 next_url = request.POST.get("next") or request.GET.get("next")
#                 if not url_has_allowed_host_and_scheme(
#                         next_url, allowed_hosts={request.get_host()},
#                         require_https=request.is_secure()):
#                     next_url = "reception_grid"
#                 return redirect(next_url)
#             else:
#                 # Failure → increment counter
#                 cache.set(cache_key, attempts + 1, timeout=LOGIN_LOCK_MINUTES * 60)
#                 error_message = "Wrong username or password."

#     return render(request, "staff/login.html", {
#         "error_message": error_message,
#         "next": request.GET.get("next", ""),
#     })


