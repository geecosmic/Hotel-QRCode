from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from core.models import Hotel, MenuItem, Payment, Room, StaffProfile, StaySession
from .models import Complaint, ServiceRequest


@override_settings(ALLOWED_HOSTS=["testserver"], STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class FeatureTests(TestCase):
    def setUp(self):
        self.hotel = Hotel.objects.create(name="Eko", slug="eko", vat_rate=10)
        self.room = Room.objects.create(hotel=self.hotel, room_number="7")
        self.stay = StaySession.objects.create(hotel=self.hotel, room=self.room, guest_name="=Bad Obi")
        self.manager = User.objects.create_user("boss", password="pass-word-123")
        StaffProfile.objects.create(user=self.manager, hotel=self.hotel, is_manager=True)

    def test_only_platform_owner_can_onboard(self):
        url = "/admin/core/hotel/onboard/"
        data = {"name": "New", "slug": "new-one", "username": "nm", "password": "Zq9!longer-pass"}
        self.client.force_login(self.manager)
        self.assertNotEqual(self.client.post(url, data).status_code, 200)
        self.assertEqual(self.client.get("/eko/reception/onboard/").status_code, 404)
        self.assertFalse(Hotel.objects.filter(slug="new-one").exists())
        self.client.force_login(User.objects.create_superuser("root", "", "pass-word-123"))
        self.assertContains(self.client.get("/admin/core/hotel/"), url)
        self.assertContains(self.client.post(url, {**data, "slug": "admin"}), "lowercase")
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertTrue(StaffProfile.objects.get(user__username="nm").is_manager)

    def test_daily_sales_download(self):
        ServiceRequest.objects.create(hotel=self.hotel, room=self.room, stay_session=self.stay, total_amount=100)
        Payment.objects.create(stay_session=self.stay, amount=50)
        self.client.force_login(self.manager)
        text = self.client.get("/eko/reception/history/daily-sales/").content.decode("utf-8-sig")
        self.assertIn("'=Bad Obi", text)
        self.assertIn("TOTAL,,,,,,110.00,50.00", text)
        for path in ["history/", "history/export/", "history/daily-sales/"]:
            self.assertEqual(self.client.get(f"/eko/reception/{path}?from=junk&to=2027-99-99").status_code, 200)

    def test_complaint_reaches_manager(self):
        guest = self.client_class()
        guest.post(f"/eko/r/{self.room.qr_token}/verify/", {"last_name": "Obi"})
        self.assertContains(guest.get(f"/eko/r/{self.room.qr_token}/"), "Complaints")
        url = f"/eko/r/{self.room.qr_token}/complaint/"
        guest.post(url, {"category": "noise", "message": "Loud generator"})
        self.assertContains(guest.get(url), "Loud generator")
        self.client.force_login(self.manager)
        self.assertContains(self.client.get("/eko/reception/complaints/"), "Loud generator")
        c = Complaint.objects.get()
        self.client.post(f"/eko/reception/complaints/{c.id}/resolve/", {"action_taken": "Moved"})
        c.refresh_from_db()
        self.assertEqual((c.status, c.resolved_by), ("resolved", self.manager))
