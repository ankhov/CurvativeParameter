from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from main.models import CalculationResult, Table


class PressureDatasetTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("pressure-owner")
        self.client.force_login(self.owner)
        self.create = reverse("dataset_create") + "?mode=pressure"
        self.api = reverse("api_calculate")
        self.data = dict(title="Серия давления", solution="A + B", temperature="278,15",
                         points="x2;P\n0.8;2.7858\n0.2;4.4322", p1="4,981", p2="2.237")

    def save_series(self):
        response = self.client.post(self.create, self.data)
        self.assertEqual(response.status_code, 302)
        table = Table.objects.get()
        self.assertRedirects(response, f"{reverse('calculate')}?mode=pressure&dataset={table.pk}")
        return table

    def test_saved_points_used_by_calculation_history_and_evaluation(self):
        table = self.save_series()
        self.assertEqual(table.saturation, [4.981, 2.237])
        self.assertEqual(table.xy(), ([0.2, 0.8], [4.4322, 2.7858]))
        self.assertNotContains(self.client.get(reverse("calculate")), table.title)
        self.assertContains(self.client.get(reverse("calculate"), {"mode": "pressure"}), table.title)
        self.assertContains(self.client.get(reverse("dataset_detail", args=[table.pk])), "Давление P")
        params = dict(mode="pressure", dataset=table.pk, method="gradient_step")
        run = self.client.post(self.api, dict(params, p1="100", points="invalid")).json()
        self.assertLess(run["metrics"]["rmse"], 1e-5)
        self.assertEqual(run["dataset"]["title"], table.title)
        self.assertEqual(run["dataset"]["saturation"], table.saturation)
        res = CalculationResult.objects.get()
        self.assertEqual(res.table_id, table.pk)
        evaluation = self.client.post(reverse("api_evaluate", args=[table.pk]), {"a12": 0, "a21": 0}).json()
        self.assertAlmostEqual(evaluation["metrics"]["rmse"], 0)
        self.assertEqual(len(evaluation["rows"]), 2)
        self.assertEqual(self.client.post(self.api, dict(params, mode="energy")).status_code, 404)
        self.assertEqual(self.client.get(reverse("compare_isotherms", args=[table.pk])).status_code, 404)
        self.client.post(reverse("dataset_delete", args=[table.pk]))
        old = self.client.get(reverse("result_detail", args=[res.pk])).context["result_json"]
        self.assertEqual(old["curve"], run["curve"])
        self.assertIsNone(old["dataset"]["id"])

    def test_csv_and_validation(self):
        for changes in ({"p1": 0}, {"p2": ""}, {"points": "0;1\n0.5;4\n1;2"}, {"points": "0.1;0\n0.5;1"}):
            response = self.client.post(self.create, {**self.data, **changes})
            self.assertTrue(response.context["form"].errors)
        self.assertFalse(Table.objects.exists())
        csv = SimpleUploadedFile("pressure.csv", b"x2;P,kPa\n0,1;2,22\n0,3;3,33")
        self.client.post(self.create, dict(self.data, file=csv))
        self.assertEqual(Table.objects.get().xy(), ([0.1, 0.3], [2.22, 3.33]))

    def test_history_transfer_and_permissions(self):
        run = self.client.post(self.api, dict(self.data, mode="pressure", method="gradient")).json()
        url = self.create + "&result=" + str(run["result_id"])
        initial = self.client.get(url).context["form"].initial
        self.assertEqual(initial["points"], "0.2;4.4322\n0.8;2.7858")
        self.assertEqual(initial["p2"], 2.237)
        table = self.save_series()
        self.client.force_login(User.objects.create_user("other-pressure-user"))
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertNotContains(self.client.get(reverse("calculate"), {"mode": "pressure"}), table.title)
        response = self.client.post(self.api, dict(mode="pressure", dataset=table.pk, method="gradient"))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.client.get(reverse("dataset_detail", args=[table.pk])).status_code, 404)
