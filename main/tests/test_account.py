from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse

from main.models import CalculationResult, Point, Table
from .test_web import make_table


class AccountDataTests(TestCase):
    def test_registration_ignores_email_and_links_notice(self):
        page = self.client.get(reverse("register"))
        self.assertNotContains(page, 'name="email"')
        self.assertContains(page, reverse("data_info"))
        password = "synthetic-password-728"
        self.client.post(reverse("register"), {"username": "demo", "password1": password,
                         "password2": password, "email": "unused@example.invalid"})
        self.assertEqual(User.objects.get(username="demo").email, "")

    def test_access_and_erasure(self):
        client = Client(enforce_csrf_checks=True)
        url = reverse("account_data")
        self.assertEqual(client.get(url).status_code, 302)
        owner = User.objects.create_user("owner", "legacy@example.invalid", "test-password")
        other = User.objects.create_user("other")
        private, foreign, shared = make_table(owner), make_table(other), make_table(None)
        client.force_login(owner)
        self.assertContains(client.get(url), owner.email)
        token = client.cookies["csrftoken"].value
        result = client.post(reverse("api_calculate"), {"dataset": private.pk, "method": "gradient",
                             "csrfmiddlewaretoken": token}).json()["result_id"]
        self.assertEqual(client.post(url, {"password": "test-password"}).status_code, 403)
        self.assertContains(client.post(url, {"password": "wrong", "csrfmiddlewaretoken": token}),
                            "Аккаунт сохранён")
        self.assertTrue(CalculationResult.objects.filter(pk=result).exists())
        self.assertEqual(client.post(url, {"password": "test-password", "csrfmiddlewaretoken": token,
                                           "user_id": other.pk}).status_code, 302)
        self.assertFalse(User.objects.filter(pk=owner.pk).exists())
        self.assertFalse(Point.objects.filter(table_id=private.pk).exists())
        self.assertFalse(CalculationResult.objects.filter(pk=result).exists())
        self.assertSetEqual(set(Table.objects.values_list("pk", flat=True)), {foreign.pk, shared.pk})
        self.assertTrue(User.objects.filter(pk=other.pk).exists())
        self.assertEqual(client.get(url).status_code, 302)
