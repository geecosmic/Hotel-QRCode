from django.test import TestCase

# Create your tests here.
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

User = get_user_model()


class LoginRateLimitTest(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.login_url = reverse("rate_limited_login")  # Replace with your URL name
        self.user = User.objects.create_user(
            username="staff_test", password="CorrectPassword123!"
        )

    def test_x_forwarded_for_spoofing_protection(self):
        """
        Verifies that changing the X-Forwarded-For header does not reset
        the rate limit counter when requests come from the same client.
        """
        for attempt in range(10):
            # Simulate a client sending a different X-Forwarded-For header each time
            fake_ip = f"203.0.113.{attempt + 1}"
            response = self.client.post(
                self.login_url,
                data={"username": "staff_test", "password": "WrongPassword"},
                HTTP_X_FORWARDED_FOR=fake_ip,
            )

        # If your fix works, the account/IP should now be locked out
        self.assertContains(response, "Too many failed attempts")
