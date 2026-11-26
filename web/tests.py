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


class StaticVersionTests(TestCase):
    """CSS/JS links carry a version, so browsers never keep using an old stylesheet."""

    def test_home_page_css_and_js_are_versioned(self):
        import re
        html = self.client.get(reverse("web:home")).content.decode()
        links = re.findall(r'(?:href|src)="(/static/(?:web|Manager)/[^"]+\.(?:css|js)[^"]*)"', html)
        self.assertTrue(links)
        for link in links:
            self.assertRegex(link, r"\?v=\d+$", link)

    def test_version_changes_when_the_file_changes(self):
        import os
        from django.contrib.staticfiles import finders
        from Manager.templatetags.static_version import static_v
        path = finders.find("web/css/base.css")
        before = static_v("web/css/base.css")
        stat = os.stat(path)
        try:
            os.utime(path, (stat.st_atime, stat.st_mtime + 60))
            self.assertNotEqual(static_v("web/css/base.css"), before)
        finally:
            os.utime(path, (stat.st_atime, stat.st_mtime))
