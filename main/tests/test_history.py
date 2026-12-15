from io import BytesIO
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from main.models import CalculationResult
from .test_web import make_table


class HistoryTests(TestCase):
    url = reverse("result_list")

    def setUp(self):
        self.user = User.objects.create_user("history")
        self.client.force_login(self.user)
        self.table = make_table(self.user, title="Series 14")
        self.fields = dict(user=self.user, table=self.table, title=self.table.title, method="gradient",
                           algorithm="Градиентный спуск", param_a=1, param_b=2, iterations=10,
                           exec_time=0.01, table_data=[], converged=True)

    def test_status_filter_preserves_search_and_resets_page(self):
        for status, flag in [("met", True), ("limit", False), ("unknown", None)]:
            CalculationResult.objects.create(**{**self.fields, "converged": flag})
        for status, flag in [("met", True), ("limit", False), ("unknown", None)]:
            with self.subTest(status=status):
                page = self.client.get(self.url, {"q": "Series", "status": status, "page": 2})
                self.assertEqual([r.converged for r in page.context["results"]], [flag])
                self.assertContains(page, 'name="status" value="' + status + '"')
                self.assertIn("status=" + status, page.context["history_suffix"])
                self.assertContains(page, 'href="?q=Series"')

    def test_saved_comparison_preserves_order_and_snapshots(self):
        url = reverse("compare_results")
        ids = [self.client.post(reverse("api_calculate"), {"dataset": self.table.pk, "method": m})
               .json()["result_id"] for m in ("gradient", "gauss")]
        self.table.delete()
        response = self.client.get(url, {"run": ids[::-1], "q": "Ethanol", "page": "2"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([s["id"] for s in response.context["series"]], ids[::-1])
        self.assertEqual(len(response.context["series"][0]["curve"]["x"]), 201)
        self.assertContains(response, "q=Ethanol&amp;page=2")
        other = User.objects.create_user("another-history")
        self.client.force_login(other)
        self.assertEqual(self.client.get(url, {"run": ids}).status_code, 404)

    def test_saved_comparison_validates_quantity_and_size(self):
        url = reverse("compare_results")
        first = CalculationResult.objects.create(**self.fields)
        pressure = CalculationResult.objects.create(**self.fields, metrics={
            "pressure": {"temperature": 300, "saturation": [10, 20]}})
        for ids in ([first.pk], [first.pk, first.pk], [first.pk, pressure.pk], list(range(1, 7)), ["x", "2"]):
            self.assertEqual(self.client.get(url, {"run": ids}).status_code, 400)
        other = CalculationResult.objects.create(**self.fields, metrics=pressure.metrics)
        page = self.client.get(url, {"run": [pressure.pk, other.pk]})
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "кПа")

    def test_search_by_mixture_survives_dataset_deletion(self):
        self.client.post(reverse("api_calculate"), {"dataset": self.table.pk, "method": "gradient"})
        self.table.delete()
        page = self.client.get(self.url, {"q": "ETHANOL", "temperature": "278,15"})
        self.assertContains(page, "Series 14")
        self.assertContains(page, "1-Chlorobutane(1) + Ethanol(2)")

    def test_temperature_uses_recorded_conditions_and_legacy_fallback(self):
        legacy = CalculationResult.objects.create(**self.fields)
        energy = CalculationResult.objects.create(**self.fields, metrics={"energy": {"temperature": 295.25}})
        pressure = CalculationResult.objects.create(**self.fields, metrics={"pressure": {"temperature": 295.25}})
        for value, kind, match in [("278.15", "", legacy), ("295,25", "energy", energy),
                                   ("295.25", "pressure", pressure)]:
            with self.subTest(value=value, kind=kind):
                page = self.client.get(self.url, {"temperature": value, "kind": kind})
                self.assertEqual(list(page.context["results"]), [match])

    def test_invalid_temperature_does_not_return_unfiltered_history(self):
        CalculationResult.objects.create(**self.fields)
        page = self.client.get(self.url, {"temperature": "invalid"})
        self.assertNotContains(page, "Series 14")
        self.assertContains(page, 'aria-invalid="true"')

    def test_report_marks_unconverged_parameters_and_measured_range(self):
        self.client.post(reverse("api_calculate"), dict(
            mode="energy", method="gradient", temperature="298.15", points="0.2;320\n0.5;500\n0.8;320"))
        result = CalculationResult.objects.get()
        result.converged = False
        result.save(update_fields=["converged"])
        response = self.client.get(reverse("result_export", args=[result.pk]), {"format": "zip", "lang": "en"})
        with ZipFile(BytesIO(response.content)) as archive:
            with ZipFile(BytesIO(archive.read("report.docx"))) as report:
                document = report.read("word/document.xml").decode()
                self.assertIn("Iteration limit", document)
                self.assertIn("0.2 ≤ x₂ ≤ 0.8", document)
            self.assertIn("not converged", archive.read("parameters.tex").decode())

    def test_english_method_search_matches_the_visible_name(self):
        CalculationResult.objects.create(**self.fields)
        self.client.cookies["django_language"] = "en"
        page = self.client.get(self.url, {"q": "gradient descent"})
        self.assertContains(page, "Series 14")

    def test_return_to_page_two_after_open_and_delete(self):
        CalculationResult.objects.bulk_create([
            CalculationResult(**self.fields, metrics={"energy": {"temperature": 278.15 if i < 43 else 300}})
            for i in range(100)
        ])
        query = {"q": "Ethanol", "kind": "energy", "temperature": "278,15",
                 "order": "old", "method": "gradient", "page": "2"}
        page = self.client.get(self.url, query)
        results = page.context["results"]
        self.assertEqual(results.paginator.count, 43)
        self.assertEqual(results.number, 2)
        self.assertEqual(len(results), 20)
        self.assertTrue({"table_data", "history"} <= results[0].get_deferred_fields())
        pk = results[0].pk
        detail = self.client.get(reverse("result_detail", args=[pk]), query)
        self.assertContains(detail, reverse("result_list") + "?q=Ethanol")
        response = self.client.post(reverse("result_delete", args=[pk]) + "?" + page.wsgi_request.GET.urlencode())
        location = urlsplit(response.url)
        self.assertEqual(location.path, self.url)
        self.assertEqual(parse_qs(location.query), {k: [v] for k, v in query.items()})
        self.assertNotIn(pk, [row.pk for row in self.client.get(response.url).context["results"]])
