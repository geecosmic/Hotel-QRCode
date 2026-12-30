"""Manager-only voiding of delivered orders."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.decorators import superuser_required
from .models import OrderAudit, ServiceRequest


@login_required
@superuser_required
@require_POST
def staff_void_order(request, req_id):
    reason = request.POST.get("reason", "").strip()[:180]

    with transaction.atomic():
        order = get_object_or_404(ServiceRequest.objects.select_for_update(), id=req_id, hotel=request.hotel)

        if order.status not in ("delivered", "completed"):
            messages.error(request, "Only delivered orders can be voided.")
        elif not reason:
            messages.error(request, "Enter a reason for voiding this order.")
        else:
            order.status = "cancelled"
            order.cancel_reason = f"Voided: {reason}"
            order.cancelled_at = timezone.now()
            order.save(update_fields=["status", "cancel_reason", "cancelled_at", "updated_at"])
            OrderAudit.objects.create(
                order=order, action="Voided", amount=order.total_amount,
                reason=reason, user=request.user)
            messages.success(request, "Order voided.")

    return redirect("stay_folio", stay_id=order.stay_session_id)
