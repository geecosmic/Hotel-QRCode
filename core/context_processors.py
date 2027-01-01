from core.tenancy import is_manager


def hotel_context(request):
    hotel = getattr(request, "hotel", None)
    if hotel is None or not request.user.is_authenticated:
        return {}
    manager = is_manager(request.user, hotel)
    return {"hotel": hotel, "is_manager": manager,
            "open_complaints": hotel.complaints.filter(status="open").count() if manager else 0}
