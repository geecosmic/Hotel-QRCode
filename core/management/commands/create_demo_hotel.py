from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction

from concierge.models import OrderAudit
from core.models import GuestRegistration, Hotel, Payment, StaffProfile


class Command(BaseCommand):
    help = "Create the demo hotel and give it any records or staff that have no hotel."

    @transaction.atomic
    def handle(self, *args, **options):
        demo, created = Hotel.objects.get_or_create(slug="demo", defaults={"name": "Demo Hotel"})
        orphans = User.objects.filter(is_superuser=False, staff_profile__isnull=True)
        count = 0
        for user in orphans:
            StaffProfile.objects.create(user=user, hotel=demo)
            count += 1
        for model in (Payment, GuestRegistration, OrderAudit):
            count += model.objects.filter(hotel__isnull=True).update(hotel=demo)
        state = "Created" if created else "Found"
        self.stdout.write(f"{state} {demo.name} (demo). Assigned {count} orphaned record(s).")
