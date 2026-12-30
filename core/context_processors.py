from core.models import Hotel

def hotel_context(request):
    if not request.user.is_authenticated:
        return {}
    return {"hotel": Hotel.objects.first()}