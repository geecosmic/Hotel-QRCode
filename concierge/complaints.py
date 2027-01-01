"""Guest complaints, read and resolved by managers."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from core.decorators import superuser_required, valid_room_session
from .models import Complaint

MAX_OPEN_PER_STAY = 5


@require_http_methods(["GET", "POST"])
@valid_room_session
def guest_complaint(request, qr_token, room, stay):
    if request.method == "POST" and "clear" in request.POST:
        stay.complaints.update(hidden_by_guest=True)  # the manager keeps them
        return redirect("guest_complaint", qr_token=qr_token)

    if request.method == "POST":
        category = request.POST.get("category", "")
        text = request.POST.get("message", "").strip()[:1000]
        if category not in dict(Complaint.CATEGORIES) or not text:
            messages.error(request, "Choose a subject and tell us what happened.")
        elif stay.complaints.filter(status="open").count() >= MAX_OPEN_PER_STAY:
            messages.error(request, "We have your earlier complaints. Please call reception.")
        else:
            Complaint.objects.create(stay=stay, room=room, category=category, message=text)
            messages.success(request, "Thank you. The manager has received your complaint.")
        return redirect("guest_complaint", qr_token=qr_token)

    return render(request, "guest/complaint.html", {
        "room": room, "hotel": room.hotel, "stay": stay,
        "categories": Complaint.CATEGORIES, "complaints": stay.complaints.filter(hidden_by_guest=False)})


@login_required
@superuser_required
def staff_complaints(request):
    show = "resolved" if request.GET.get("show") == "resolved" else "open"
    complaints = (Complaint.objects.filter(hotel=request.hotel, status=show)
                  .select_related("room", "stay", "resolved_by"))
    return render(request, "staff/complaints.html", {
        "complaints": complaints, "show": show, "active_tab": "complaints"})


@login_required
@superuser_required
@require_POST
def staff_complaint_resolve(request, complaint_id):
    complaint = get_object_or_404(Complaint, id=complaint_id, hotel=request.hotel, status="open")
    complaint.status = "resolved"
    complaint.action_taken = request.POST.get("action_taken", "").strip()[:300]
    complaint.resolved_by = request.user
    complaint.resolved_at = timezone.now()
    complaint.save()
    messages.success(request, "Complaint marked as resolved.")
    return redirect("staff_complaints")
