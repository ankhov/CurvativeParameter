import csv
import io
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from main.models import CalculationResult, ReferenceEntry
from main.security import calculation_slot
from .test_web import make_table


class StandTests(TestCase):
    def setUp(self):
        # Keep consecutive requests inside the same quota window, even at :59.
        self.enterContext(patch("main.security.time")).time.return_value = 120
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = User.objects.create_user("stand-test")
        self.table = make_table(self.user)
        self.client.force_login(self.user)
        self.data = {"dataset": self.table.pk, "method": "gradient"}
        self.url = reverse("api_calculate")

    @override_settings(CALCULATIONS_PER_MINUTE=1)
    def test_quota_leaves_reference_available(self):
        self.assertEqual(self.client.post(self.url, self.data).status_code, 200)
        response = self.client.post(self.url, self.data)
        self.assertEqual(response.status_code, 429)
        self.assertIn("error", response.json())
        self.assertEqual(self.client.get(reverse("reference")).status_code, 200)
        self.assertEqual(CalculationResult.objects.count(), 1)

    def test_busy_slot_and_numeric_overflow(self):
        with calculation_slot:
            self.assertEqual(self.client.post(self.url, self.data).status_code, 429)
        self.table.points.update(y_value=1e300)
        self.assertEqual(self.client.post(self.url, self.data).status_code, 400)
        self.assertFalse(CalculationResult.objects.exists())
        self.table.points.update(y_value=100)
        self.assertEqual(self.client.post(self.url, self.data).status_code, 200)

    @override_settings(LOGIN_PER_MINUTE=1)
    def test_login_limits_and_audit_fields(self):
        self.client.logout()
        payload = {"username": "sample-user", "password": "sample-secret"}
        with self.assertLogs("stand.audit", level="INFO") as log:
            self.client.post(reverse("login"), payload)
            response = self.client.post(reverse("admin:login"), payload)
        self.assertEqual(response.status_code, 429)
        self.assertEqual([record.getMessage() for record in log.records],
                         ["login_failed", "request_rejected status=429"])

    def test_body_limit(self):
        response = self.client.post(self.url, b"x" * (2 * 1024 * 1024 + 1),
                                    content_type="application/octet-stream")
        self.assertEqual(response.status_code, 413)
        self.assertIn("error", response.json())

    def test_csv_text_and_numeric_columns(self):
        entry = ReferenceEntry.objects.first()
        entry.system = " =1+1"
        entry.a12 = -2.5
        entry.save()
        response = self.client.get(reverse("reference_export"))
        rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
        self.assertEqual(next(row for row in rows if row[0] == "' =1+1")[2], "-2.5")
        self.table.title = '=1+1,"пример"'
        self.table.save()
        pk = self.client.post(self.url, self.data).json()["result_id"]
        response = self.client.get(reverse("result_export", args=[pk]))
        self.assertEqual(next(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))[0],
                         "# " + self.table.title)
