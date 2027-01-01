"""CSV downloads for managers."""
import csv
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db import models
from django.http import HttpResponse
from django.utils import timezone

from core.decorators import superuser_required
from core.models import Payment, StaySession
from .models import ServiceRequest


def parse_date(text):
    try:
        return date.fromisoformat((text or "").strip())
    except ValueError:
        return None


def filtered_stays(request):
    """The History page filters, apart from the dates."""
    stays = StaySession.objects.filter(hotel=request.hotel).select_related("room", "hotel")
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    if q:
        stays = stays.filter(models.Q(guest_name__icontains=q) |
                             models.Q(room__room_number__icontains=q))
    if status in ("active", "checked_out"):
        stays = stays.filter(status=status)
    return stays.order_by("-checked_in_at"), q, status


def safe(value):
    """Stop spreadsheet programs running text such as =HYPERLINK(...)."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def csv_response(filename, header, rows):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")  # so Excel reads names correctly
    writer = csv.writer(response)
    writer.writerow(header)
    writer.writerows([safe(v) for v in row] for row in rows)
    return response


def when(value):
    return timezone.localtime(value).strftime("%Y-%m-%d %H:%M") if value else ""


@login_required
@superuser_required
def stay_history_csv(request):
    stays = filtered_stays(request)[0]
    start, end = parse_date(request.GET.get("from")), parse_date(request.GET.get("to"))
    if start:
        stays = stays.filter(checked_in_at__date__gte=start)
    if end:
        stays = stays.filter(checked_in_at__date__lte=end)
    return csv_response(
        f"stay-history-{timezone.localdate()}.csv",
        ["Room", "Guest", "Check-in", "Check-out", "Total Billed", "Total Paid", "Balance Due", "Status"],
        ([s.room.room_number, s.guest_name, when(s.checked_in_at), when(s.checked_out_at),
          s.total_billed, s.total_paid, s.balance_due, s.get_status_display()] for s in stays))


@login_required
@superuser_required
def daily_sales_csv(request):
    """One row per day, room and guest: what was sold and what was collected."""
    today = timezone.localdate()
    start = parse_date(request.GET.get("from"))
    end = parse_date(request.GET.get("to")) or today
    start = start or min(today, end)  # no dates chosen: today only
    end = min(end, today)

    stays = {s.id: s for s in filtered_stays(request)[0]}
    days = defaultdict(lambda: {"orders": Decimal("0"), "room": Decimal("0"), "paid": Decimal("0")})

    orders = (ServiceRequest.objects.filter(hotel=request.hotel, created_at__date__range=(start, end))
              .exclude(status="cancelled"))
    for order in orders:
        if order.stay_session_id in stays:
            day = timezone.localdate(order.created_at)
            days[day, order.stay_session_id]["orders"] += order.total_amount

    for payment in Payment.objects.filter(hotel=request.hotel, created_at__date__range=(start, end)):
        if payment.stay_session_id in stays:
            day = timezone.localdate(payment.created_at)
            days[day, payment.stay_session_id]["paid"] += payment.amount

    for stay in stays.values():
        registration = getattr(stay, "registration", None)
        if registration:
            first = timezone.localdate(stay.checked_in_at)
            for night in range(registration.nights):
                day = first + timedelta(days=night)
                if start <= day <= end:
                    days[day, stay.id]["room"] += registration.nightly_rate

    rows, total_sales, total_paid = [], Decimal("0"), Decimal("0")
    for (day, stay_id), amounts in sorted(
            days.items(), key=lambda item: (item[0][0], stays[item[0][1]].room.room_number)):
        stay = stays[stay_id]
        bill = stay.charges_on(amounts["orders"] + amounts["room"])
        charges = sum((line["amount"] for line in bill["lines"]), Decimal("0"))
        total_sales += bill["total"]
        total_paid += amounts["paid"]
        rows.append([day.isoformat(), stay.room.room_number, stay.guest_name, amounts["orders"],
                     amounts["room"], charges, bill["total"], amounts["paid"]])
    rows.append(["TOTAL", "", "", "", "", "", total_sales, total_paid])

    return csv_response(
        f"daily-sales-{start}-to-{end}.csv",
        ["Date", "Room", "Guest", "Orders", "Room charge", "Tax and service", "Total sales", "Payments received"],
        rows)
