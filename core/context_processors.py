from core.tenancy import is_manager


def hotel_context(request):
    hotel = getattr(request, "hotel", None)
    if hotel is None or not request.user.is_authenticated:
        return {}
    return {"hotel": hotel, "is_manager": is_manager(request.user, hotel)}
