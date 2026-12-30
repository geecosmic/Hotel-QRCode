import io

from django.contrib.auth.models import Permission, User
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from core.models import (Category, Hotel, MenuItem, Payment, Room, StaffProfile,
                         StaySession)
from .models import ServiceRequest


@override_settings(BASE_DOMAIN="localhost:8000", ALLOWED_HOSTS=[".localhost", "localhost"], STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class TenancyTests(TestCase):
    def setUp(self):
        cache.clear()
        self.a, self.b = [Hotel.objects.create(name=n, slug=n) for n in ("aaa", "bbb")]
        self.room = Room.objects.create(hotel=self.b, room_number="B1")
        self.stay = StaySession.objects.create(hotel=self.b, room=self.room, guest_name="Secret Guest")
        self.item = MenuItem.objects.create(hotel=self.b, name="Bsoup", category="Food", price=5)
        self.cat = Category.objects.create(hotel=self.b, name="Bcat")
        self.order = ServiceRequest.objects.create(
            hotel=self.b, room=self.room, stay_session=self.stay, total_amount=5,
            items=[{"name": "Bsoup", "qty": 1, "price": "5"}])
        Payment.objects.create(stay_session=self.stay, amount=3)
        self.manager = User.objects.create_user("ma", password="pass-word-123", is_staff=True)
        StaffProfile.objects.create(user=self.manager, hotel=self.a, is_manager=True)

    def get(self, host, path, **kw):
        return self.client.get(path, HTTP_HOST=f"{host}:8000", **kw)

    def test_hosts(self):
        self.assertContains(self.get("localhost", "/"), "Hotel QR")
        self.assertEqual(self.get("localhost", "/aaa/reception/").status_code, 302)
        self.assertEqual(self.get("localhost", "/unknown/reception/").status_code, 404)
        self.b.is_active = False
        self.b.save()
        self.assertEqual(self.get("localhost", "/bbb/").status_code, 404)

    def test_other_hotels_staff_get_403(self):
        self.client.force_login(self.manager)
        for path in ["/reception/", "/reception/reports/", f"/reception/stays/{self.stay.id}/folio/"]:
            self.assertEqual(self.get("localhost", "/bbb" + path).status_code, 403, path)

    def test_ids_from_another_hotel_are_not_found(self):
        self.client.force_login(self.manager)
        for name, args in [("stay_folio", [self.stay.id]), ("staff_new_order", [self.stay.id]),
                           ("registration_record", [self.stay.id]), ("staff_menu_edit", [self.item.id]),
                           ("staff_categories_edit", [self.cat.id]), ("register_guest", [self.room.id]),
                           ("reception_qr_single", [self.room.id]), ("staff_rooms_edit", [self.room.id])]:
            self.assertEqual(self.get("localhost", "/aaa" + reverse(name, args=args)).status_code, 404, name)
        for name, args in [("advance_request", [self.order.id]), ("staff_cancel_order", [self.order.id]),
                           ("staff_void_order", [self.order.id]), ("stay_checkout", [self.stay.id]),
                           ("staff_menu_toggle", [self.item.id]), ("staff_rooms_delete", [self.room.id])]:
            r = self.client.post("/aaa" + reverse(name, args=args), HTTP_HOST="localhost:8000")
            self.assertEqual(r.status_code, 404, name)

    def test_lists_show_only_own_hotel(self):
        self.client.force_login(self.manager)
        for name in ["reception_grid", "staff_history", "staff_orders_board", "staff_menu_list",
                     "staff_categories_list", "staff_reports", "staff_rooms_list",
                     "reception_qr_codes", "room_status", "staff_users_list", "staff_settings"]:
            r = self.get("localhost", "/aaa" + reverse(name))
            self.assertEqual(r.status_code, 200, name)
            for secret in ["Secret Guest", "Bsoup", "Bcat", "B1<"]:
                self.assertNotContains(r, secret, msg_prefix=name)

    def test_login_is_per_hotel(self):
        data = {"username": "ma", "password": "pass-word-123"}
        r = self.client.post("/bbb/login/", data, HTTP_HOST="localhost:8000")
        self.assertContains(r, "Wrong username or password")
        r = self.client.post("/aaa/login/", data, HTTP_HOST="localhost:8000")
        self.assertEqual(r.status_code, 302)

    def test_old_qr_link_moves_to_hotel_path(self):
        r = self.get("localhost", f"/q/{self.room.qr_alias}/")
        self.assertTrue(r.url.startswith("http") and "localhost:8000/bbb/r/" in r.url)

    def test_admin_is_isolated(self):
        self.manager.user_permissions.set(Permission.objects.filter(
            content_type__app_label__in=["core", "concierge"]))
        self.client.force_login(self.manager)
        r = self.get("localhost", "/admin/core/room/")
        self.assertNotContains(r, "B1<")
        self.assertEqual(self.get("localhost", "/admin/core/hotel/").status_code, 403)
        self.assertNotContains(self.get("localhost", "/admin/core/menuitem/add/"), 'name="hotel"')
        self.client.post("/admin/core/menuitem/add/", {
            "category": "Food", "section": "food", "name": "Arice", "price": "1",
            "is_available": "on"}, HTTP_HOST="localhost:8000")
        self.assertEqual(MenuItem.objects.get(name="Arice").hotel, self.a)

    def test_demo_command(self):
        loose = User.objects.create_user("loose")
        call_command("create_demo_hotel", stdout=io.StringIO())
        self.assertEqual(loose.staff_profile.hotel.slug, "demo")
