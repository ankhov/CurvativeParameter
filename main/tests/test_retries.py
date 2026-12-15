from uuid import uuid4

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from main.models import CalculationResult
from .test_web import make_table


class CalculationRetryTests(TestCase):
    url = reverse("api_calculate")

    def setUp(self):
        self.user = User.objects.create_user("retry")
        self.client.force_login(self.user)
        self.data = dict(mode="energy", temperature="298,15", method="gradient_step",
                         points="0.2;320\n0.5;500\n0.8;320", request_id=str(uuid4()))

    def test_recovery_only_finds_an_existing_run_for_its_owner(self):
        url = reverse("api_recover")
        payload = {"recovery_id": self.data["request_id"]}
        self.assertIsNone(self.client.post(url, payload).json()["result_id"])
        self.assertFalse(CalculationResult.objects.exists())
        pk = self.client.post(self.url, self.data).json()["result_id"]
        self.assertEqual(self.client.post(url, payload).json(), {"result_id": pk})
        self.client.force_login(User.objects.create_user("another"))
        self.assertIsNone(self.client.post(url, payload).json()["result_id"])
        self.assertEqual(self.client.post(url, {"recovery_id": ""}).status_code, 400)

    def test_lost_response_returns_original_run_but_new_launch_is_independent(self):
        first = self.client.post(self.url, self.data).json()
        self.assertIn("result_id", first)
        retry = self.client.post(self.url, {**self.data, "temperature": "298.15"}).json()
        self.assertEqual(retry["result_id"], first["result_id"])
        self.assertEqual(retry, first)
        fresh = self.client.post(self.url, {**self.data, "request_id": str(uuid4())}).json()
        self.assertNotEqual(fresh["result_id"], first["result_id"])
        self.assertEqual(CalculationResult.objects.count(), 2)

    def test_saved_comparison_reuses_all_five_runs(self):
        data = dict(dataset=make_table(self.user).pk, method="all", save_comparison="1",
                    request_id=str(uuid4()))
        first = self.client.post(self.url, data).json()
        self.assertEqual(len(first["runs"]), 5)
        retry = self.client.post(self.url, data).json()
        self.assertEqual(retry["result_id"], first["result_id"])
        self.assertEqual(retry, first)

    def test_reused_id_for_other_inputs_is_rejected(self):
        self.client.post(self.url, self.data)
        for change in [dict(temperature="310"), dict(method="gradient"), dict(points="0.2;310\n0.5;500")]:
            with self.subTest(change=change):
                response = self.client.post(self.url, {**self.data, **change})
                self.assertEqual(response.status_code, 409)
                self.assertIn("error", response.json())
        self.assertEqual(CalculationResult.objects.count(), 1)

    def test_pressure_retry_includes_saturation_conditions(self):
        data = dict(self.data, mode="pressure", p1="4.981", p2="2.237", points="0.2;4.4322\n0.8;2.7858")
        first = self.client.post(self.url, data).json()
        self.assertIn("result_id", first)
        self.assertEqual(self.client.post(self.url, {**data, "p1": "5"}).status_code, 409)
        self.assertEqual(self.client.post(self.url, data).json(), first)

    def test_owner_scope_and_stale_account(self):
        first = self.client.post(self.url, self.data).json()
        other = User.objects.create_user("other")
        self.client.force_login(other)
        stale = self.client.post(self.url, {**self.data, "owner_id": self.user.pk})
        self.assertEqual(stale.status_code, 409)
        second = self.client.post(self.url, self.data).json()
        self.assertNotEqual(first["result_id"], second["result_id"])
        self.assertEqual(CalculationResult.objects.get(user=other).pk, second["result_id"])

    def test_invalid_id_does_not_create_a_run(self):
        self.assertEqual(self.client.post(self.url, dict(self.data, request_id="bad")).status_code, 400)
        self.assertFalse(CalculationResult.objects.exists())
