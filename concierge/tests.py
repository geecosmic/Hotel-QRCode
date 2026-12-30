import json

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from core.models import Category, Hotel, MenuItem, Room, StaySession

from .models import ServiceRequest


@override_settings(BASE_DOMAIN="localhost:8000", ALLOWED_HOSTS=[".localhost", "localhost"], STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class FlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client.defaults["HTTP_HOST"] = "test.localhost:8000"
        self.hotel = Hotel.objects.create(name="Test", slug="test")
        self.room = Room.objects.create(hotel=self.hotel, room_number="101")
        self.stay = StaySession.objects.create(hotel=self.hotel, room=self.room, guest_name="Ada Obi")
        self.item = MenuItem.objects.create(hotel=self.hotel, name="Rice", category="Food", price=1000)
        self.admin = User.objects.create_superuser("boss", "", "pass-word-123")
        self.args = [self.room.qr_token]

    def verify(self, name="obi"):
        return self.client.post("/test" + reverse("guest_verify", args=self.args), {"last_name": name})

    def order(self, items):
        return self.client.post("/test" + reverse("guest_menu", args=self.args), {"items_json": json.dumps(items)})

    def test_order_updates_bill(self):
        self.verify()
        self.order([{"id": str(self.item.id), "qty": 2}])
        self.stay.refresh_from_db()
        self.assertEqual(self.stay.total_billed, 2000)

    def test_junk_order_is_ignored(self):
        self.verify()
        for junk in [{"a": 1}, [1], [{"id": "x", "qty": "y"}]]:
            self.assertEqual(self.order(junk).status_code, 302)
        self.assertFalse(ServiceRequest.objects.exists())

    def test_lockout_survives_cleared_cookies(self):
        for _ in range(5):
            self.verify("wrong")
        self.client.cookies.clear()
        self.assertContains(self.verify(), "Too many attempts")

    def test_checkout_then_settle_debt(self):
        order = ServiceRequest.objects.create(
            hotel=self.hotel, room=self.room, stay_session=self.stay, total_amount=500)
        self.client.force_login(self.admin)
        checkout = "/test" + reverse("stay_checkout", args=[self.stay.id])
        self.client.post(checkout)
        self.stay.refresh_from_db()
        self.assertEqual(self.stay.status, "active")

        order.status = "delivered"

        order.status = "completed"

        order.save()
        self.client.post(checkout)
        self.client.post("/test" + reverse("stay_record_payment", args=[self.stay.id]), {"amount": "NaN"})
        self.client.post("/test" + reverse("stay_record_payment", args=[self.stay.id]), {"amount": "500"})
        self.assertEqual(self.stay.balance_due, 0)

    def test_tied_categories_can_move(self):
        a = Category.objects.create(hotel=self.hotel, name="A")
        b = Category.objects.create(hotel=self.hotel, name="B")
        self.client.force_login(self.admin)
        self.client.post("/test" + reverse("staff_categories_move_up", args=[b.id]))
        a.refresh_from_db()
        self.assertEqual(a.sort_order, 1)

    def test_staff_pages_render(self):
        self.client.force_login(self.admin)
        ServiceRequest.objects.create(
            hotel=self.hotel, room=self.room, stay_session=self.stay, total_amount=1000,
            items=[{"name": "Rice", "qty": 1, "price": "1000"}])
        for name in ["reception_grid", "reception_qr_codes", "staff_reports", "password_change",
                     "staff_orders_board", "staff_history", "staff_menu_list"]:
            self.assertEqual(self.client.get("/test" + reverse(name)).status_code, 200, name)
        self.assertEqual(self.client.get("/test" + reverse("stay_folio", args=[self.stay.id])).status_code, 200)

    def test_category_list_can_be_swapped_in_place(self):
        Category.objects.create(hotel=self.hotel, name="A")
        b = Category.objects.create(hotel=self.hotel, name="B")
        self.client.force_login(self.admin)
        response = self.client.post("/test" + reverse("staff_categories_move_up", args=[b.id]), follow=True)
        self.assertContains(response, 'id="category-list"')
        self.assertContains(response, 'hx-post=')


    def test_order_advances_and_records_staff(self):
        order = ServiceRequest.objects.create(
            hotel=self.hotel, room=self.room, stay_session=self.stay, total_amount=500)
        url = "/test" + reverse("advance_request", args=[order.id])
        self.client.force_login(self.admin)
        for expected in ["in_progress", "ready", "delivered"]:
            self.assertEqual(self.client.post(url).status_code, 200)
            order.refresh_from_db()
            self.assertEqual((order.status, order.handled_by), (expected, self.admin))

    def test_orders_board_needs_login(self):
        self.assertEqual(self.client.get("/test" + reverse("staff_orders_board")).status_code, 302)


