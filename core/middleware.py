"""Resolve hotel tenants from the first URL path segment.

Examples:
    example.com/acme/reception/
    example.com/acme/r/<qr-token>/

Shared Django endpoints (admin, static, media and QR aliases) remain at the
root of the domain. The tenant prefix is exposed as SCRIPT_NAME so Django's
reverse() and {% url %} automatically retain it in generated links.
"""
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseNotFound
from django.shortcuts import render
from django.urls import get_script_prefix, set_script_prefix
from django.utils.deprecation import MiddlewareMixin

from .models import Hotel
from .tenancy import can_access

SHARED = ("/admin/", "/static/", "/media/", "/q/")


class PathHotelMiddleware(MiddlewareMixin):
    """Sets request.hotel using /<hotel-slug>/ path routing."""

    def __call__(self, request):
        previous_prefix = get_script_prefix()
        try:
            return super().__call__(request)
        finally:
            set_script_prefix(previous_prefix)

    def process_request(self, request):
        request.hotel = None
        path = request.path_info or "/"
        request.META.setdefault("SCRIPT_NAME", "")

        if not any(path.startswith(prefix) for prefix in SHARED) and path != "/":
            slug, separator, remainder = path.lstrip("/").partition("/")
            hotel = Hotel.objects.filter(slug=slug, is_active=True).first()
            if hotel is not None:
                request.hotel = hotel
                script_name = f"/{slug}"
                request.META["SCRIPT_NAME"] = script_name
                request.path_info = ("/" + remainder) if separator else "/"
                set_script_prefix(script_name + "/")
            else:
                set_script_prefix("/")
        else:
            set_script_prefix("/")

    def process_view(self, request, view_func, view_args, view_kwargs):
        path = request.path_info
        if path.startswith(SHARED):
            return None

        if request.hotel is None:
            if path == "/":
                return render(request, "landing.html")
            return HttpResponseNotFound("<h1>Hotel Not Found</h1>")

        if request.user.is_authenticated and not can_access(request.user, request.hotel):
            raise PermissionDenied
        return None
