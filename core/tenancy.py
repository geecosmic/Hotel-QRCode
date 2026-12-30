"""Small helpers shared by the middleware, views and admin."""
from django.conf import settings


def user_hotel(user):
    """The hotel a staff account belongs to (None for superusers and guests)."""
    if not user.is_authenticated or user.is_superuser:
        return None
    profile = getattr(user, "staff_profile", None)
    return profile.hotel if profile else None


def can_access(user, hotel):
    return user.is_superuser or (hotel is not None and user_hotel(user) == hotel)


def is_manager(user, hotel):
    if user.is_superuser:
        return True
    profile = getattr(user, "staff_profile", None)
    return bool(profile and profile.is_manager and profile.hotel == hotel)


def hotel_url(hotel, path="/"):
    """Absolute address using the hotel's path prefix on the shared domain."""
    scheme = "http" if settings.DEBUG else "https"
    base = settings.BASE_DOMAIN.rstrip("/")
    if "://" in base:
        base = base.split("://", 1)[1]
    return f"{scheme}://{base}/{hotel.slug}{path if path.startswith('/') else '/' + path}"
