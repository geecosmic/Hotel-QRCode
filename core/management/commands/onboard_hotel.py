from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from core.models import Hotel, StaffProfile


class Command(BaseCommand):
    help = "Onboard a new hotel and its manager account."

    def add_arguments(self, parser):
        parser.add_argument("--name", required=True, help="Hotel name")
        parser.add_argument("--slug", required=True, help="Hotel slug/URL prefix")
        parser.add_argument("--manager-username", required=True, help="Manager username")
        parser.add_argument("--manager-password", required=True, help="Manager password")

    @transaction.atomic
    def handle(self, *args, **options):
        name = options["name"].strip()
        slug = options["slug"].strip().lower()
        username = options["manager_username"].strip()
        password = options["manager_password"]

        if Hotel.objects.filter(slug=slug).exists():
            raise CommandError(f"Hotel with slug '{slug}' already exists.")

        if User.objects.filter(username__iexact=username).exists():
            raise CommandError(f"Username '{username}' already exists.")

        Hotel(name=name, slug=slug).full_clean()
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

        self.stdout.write(self.style.SUCCESS(
            f"\nHotel onboarded successfully!\n"
            f"Hotel:   {hotel.name} (slug: {hotel.slug})\n"
            f"Manager: {user.username}\n"
            f"Password: {password}\n"
            f"Login URL: /login/ (or /admin/ for superuser)\n"
        ))