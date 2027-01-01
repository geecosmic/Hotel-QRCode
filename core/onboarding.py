"""Platform-owner page for creating a hotel and its first manager."""
from django import forms
from django.contrib import messages
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import redirect, render

from .models import Hotel, StaffProfile


class OnboardForm(forms.Form):
    name = forms.CharField(label="Hotel name", max_length=100)
    slug = forms.SlugField(label="URL name", help_text="Lowercase, e.g. eko-suites")
    username = forms.CharField(label="Manager username", max_length=150)
    password = forms.CharField(label="Manager password", widget=forms.PasswordInput)

    def clean_slug(self):
        slug = self.cleaned_data["slug"]
        field = Hotel._meta.get_field("slug")
        field.run_validators(slug)  # rejects admin, static, login, capitals...
        if Hotel.objects.filter(slug=slug).exists():
            raise forms.ValidationError("That URL name is taken.")
        return slug

    def clean_username(self):
        username = self.cleaned_data["username"]
        User._meta.get_field("username").run_validators(username)
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("That username is taken.")
        return username

    def clean_password(self):
        validate_password(self.cleaned_data["password"])
        return self.cleaned_data["password"]


def onboard_view(request, admin_site):
    if not request.user.is_superuser:
        raise PermissionDenied
    form = OnboardForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            hotel = Hotel.objects.create(name=data["name"], slug=data["slug"])
            user = User.objects.create_user(data["username"], password=data["password"])
            StaffProfile.objects.create(user=user, hotel=hotel, is_manager=True)
        messages.success(request, f"{hotel.name} created. Manager login: /{hotel.slug}/login/")
        return redirect("admin:onboard_hotel")
    return render(request, "admin/onboard_hotel.html", {
        **admin_site.each_context(request), "form": form, "title": "Onboard a hotel"})
