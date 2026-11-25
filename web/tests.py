from django.test import TestCase, override_settings
from django.urls import reverse

from Manager.models import CustomUser


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class IntroPageTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(email="intro@example.test", password="Xy!12345abc")

    def test_visitors_see_the_introduction_page(self):
        resp = self.client.get(reverse("web:home"))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, "web/home.html")

    def test_logged_in_users_go_straight_to_the_dashboard(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(reverse("web:home")), reverse("Manager:dashboard"))

    def test_logged_in_users_skip_login_and_signup_pages(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(reverse("Manager:login")), reverse("Manager:dashboard"))
        self.assertRedirects(self.client.get(reverse("Manager:register")), reverse("Manager:dashboard"))

    def test_after_logout_the_introduction_page_shows_again(self):
        self.client.force_login(self.user)
        self.client.post(reverse("Manager:logout"))
        self.assertEqual(self.client.get(reverse("web:home")).status_code, 200)
