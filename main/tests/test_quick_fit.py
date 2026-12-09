import csv
import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from main.models import CalculationResult, ReferenceEntry, Table


class QuickFitTests(TestCase):
    def test_continue_through_registration_and_compare_saved_measurements(self):
        import_url = reverse("dataset_create") + "?from=quick-fit"
        login_page = self.client.get(import_url, follow=True)
        self.assertEqual(login_page.context["next"], import_url)
        self.assertContains(login_page, "Зарегистрироваться")
        registered = self.client.post(reverse("register"), {
            "username": "test-researcher", "password1": "Test-project-613!", "password2": "Test-project-613!",
            "next": import_url,
        }, follow=True)
        self.assertContains(registered, "data-from-quick-fit")
        self.assertFalse(Table.objects.exists())
        body = {"temperature": "298.15003456789", "points": "0.21234567890123;30.1234567890123\n0.8;2",
                "solution": "A + B", "after_save": "compare"}
        self.assertContains(self.client.post(import_url, body), "Сохранить и сравнить методы")
        saved = self.client.post(import_url, {**body, "title": "Повтор опыта"}, follow=True)
        dataset = Table.objects.get()
        self.assertEqual(dataset.owner, User.objects.get(username="test-researcher"))
        self.assertEqual(dataset.temperature, 298.15003456789)
        self.assertEqual(dataset.xy(), ([0.21234567890123, 0.8], [30.1234567890123, 2.0]))
        self.assertEqual(saved.context["selected"], dataset.pk)
        self.assertTrue(saved.context["compare_methods"])
        self.assertFalse(CalculationResult.objects.exists())

    def test_registration_uses_local_return_path(self):
        page = self.client.get(reverse("register"), {"next": "https://example.org/"})
        self.assertEqual(page.context["next"], "")

    def test_reference_example_and_series_selection(self):
        url = reverse("quick_fit")
        demo = self.client.get(url)
        self.assertEqual(demo.context["metrics"]["n"], 16)
        self.assertAlmostEqual(demo.context["a12"], 2.486528, places=5)
        self.assertContains(demo, "10.1021/je0000874")
        series = ReferenceEntry.objects.get(system=demo.context["system"], temperature=283.15)
        self.assertContains(self.client.get(reverse("reference"), {"system": series.system}),
                            f'{url}?series={series.pk}')
        other = self.client.get(url, {"series": series.pk})
        self.assertEqual(other.context["temperature"], 283.15)
        self.assertAlmostEqual(other.context["a21"], series.a21)
        self.assertNotContains(self.client.get(url, {"new": 1}), "quick-plot-data")
        missing = ReferenceEntry.objects.get(system="2-Methyl-1-propanol(1) + n-Hexane(2)")
        self.assertEqual(self.client.get(url, {"series": missing.pk}).status_code, 404)

    def test_anonymous_upload_can_be_edited_and_exported(self):
        url = reverse("quick_fit")
        text = "x2;GE\n0.2;320\n0.5;500\n0.8;320"
        body = {"solution": "=demo", "temperature": "298,15", "points": "obsolete"}
        page = self.client.post(url, {**body, "file": SimpleUploadedFile("points.csv", text.encode())})
        self.assertContains(page, "0.5;500")
        self.assertNotContains(page, "obsolete")
        self.assertAlmostEqual(page.context["a12"], 0.8067909)
        self.assertLess(page.context["metrics"]["rmse"], 1e-9)
        result = self.client.post(url, {**body, "points": page.context["points_text"], "output": "csv"})
        records = list(csv.DictReader(io.StringIO(result.content.decode("utf-8-sig"))))
        self.assertEqual(len(records), 3)
        self.assertEqual(records[0]["System"], "'=demo")
        self.assertEqual(float(records[1]["GE_exp_J_mol"]), 500)
        self.assertAlmostEqual(float(records[0]["A12"]), page.context["a12"])
        self.assertFalse(Table.objects.exists())
        self.assertFalse(CalculationResult.objects.exists())

    def test_invalid_upload_and_degenerate_inputs_keep_recoverable_form(self):
        url = reverse("quick_fit")
        bad_file = SimpleUploadedFile("bad.csv", b"0.3;bad\n0.5;500")
        page = self.client.post(url, {"temperature": 300, "file": bad_file, "points": "old"})
        self.assertContains(page, "0.3;bad")
        self.assertNotContains(page, "quick-plot-data")
        for points in ("0.5;2\n0.5000000000000001;3", "0.2;1e308\n0.8;-1e308"):
            page = self.client.post(url, {"temperature": 300, "points": points})
            self.assertTrue(page.context["form"].non_field_errors())
            self.assertNotContains(page, "quick-plot-data")

    def test_pressure_prediction_keeps_guest_energy_fit(self):
        energy = self.client.post(reverse("quick_fit"), {
            "temperature": "300", "points": "0.2;0\n0.8;0", "solution": "Проверка"})
        token = energy.context["pressure_model"]
        url = reverse("pressure_check")
        self.assertContains(self.client.post(url, {"model": token}), "Параметры зафиксированы")
        body = {"model": token, "check": "1", "p1": "10", "p2": "20",
                "points": "x2;P\n0;11\n0.5;14\n1;21", "uncertainty": "0,2"}
        result = self.client.post(url, body)
        self.assertEqual(result.context["plot"]["u"], 0.2)
        self.assertEqual(result.context["plot"]["residual"], [-1, 1, -1])
        self.assertEqual(result.context["within"], 0)
        self.assertEqual(result.context["worst_delta"], -1)
        self.assertAlmostEqual(result.context["rmse"], 1)
        self.assertEqual([float(r[2]) for r in result.context["rows"]], [10, 15, 20])
        self.assertContains(result, "Экстраполяция", count=2)
        changed = self.client.post(url, {**body, "points": "0.5;100"})
        self.assertEqual(changed.context["plot"]["curve"], result.context["plot"]["curve"])
        self.assertAlmostEqual(changed.context["rmse"], 85)
        self.assertContains(self.client.post(url, {**body, "points": "0.5;-1"}), "Строка 1")
        self.assertEqual(self.client.post(url, {**body, "model": "invalid"}).status_code, 400)
