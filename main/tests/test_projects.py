from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from main.models import CalculationResult, Project
from .test_web import make_table


class ProjectTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("researcher")
        self.client.force_login(self.user)
        self.table = make_table(self.user)
        self.dataset = reverse("dataset_detail", args=[self.table.pk])
        self.client.post(self.dataset, {"name": "Study"})
        self.project = self.user.projects.get()
        self.detail = reverse("project_detail", args=[self.project.pk])

    def calculate(self, method="gradient"):
        return self.client.post(reverse("api_calculate"), {
            "method": method, "dataset": self.table.pk,
        }).json()["result_id"]

    def test_project_membership(self):
        self.assertContains(self.client.get(reverse("projects")), "Study")
        self.client.post(self.dataset, {"project": self.project.pk})
        self.assertEqual(self.project.datasets.count(), 1)
        self.client.post(self.detail, {"action": "rename", "name": "New name"})
        self.assertContains(self.client.get(self.detail), "New name")
        self.assertContains(self.client.get(reverse("search_index")), "New name")
        result = self.calculate()
        self.client.post(reverse("result_detail", args=[result]), {"project": self.project.pk})
        self.assertTrue(self.project.results.filter(pk=result).exists())
        self.client.post(self.detail, {"action": "delete"})
        self.assertFalse(Project.objects.exists())
        self.assertEqual(self.client.get(self.dataset).status_code, 200)
        self.assertTrue(CalculationResult.objects.filter(pk=result).exists())

    def test_private(self):
        other = User.objects.create_user("other")
        other_table = make_table(other)
        self.client.force_login(other)
        self.assertEqual(self.client.get(self.detail).status_code, 404)
        self.assertEqual(self.client.post(self.detail, {"action": "delete"}).status_code, 404)
        self.assertEqual(self.client.post(self.dataset, {"name": "Copy"}).status_code, 404)
        self.assertEqual(self.client.post(reverse("dataset_detail", args=[other_table.pk]),
                                          {"project": self.project.pk}).status_code, 404)
        self.assertNotContains(self.client.get(reverse("search_index")), "Study")
        self.assertFalse(other.projects.exists())

    def test_comparisons(self):
        a, b = self.calculate(), self.calculate("gauss")
        url = reverse("compare_results") + f"?run={b}&run={a}"
        for _ in range(2):
            self.assertRedirects(self.client.post(url, {"project": self.project.pk}), self.detail)
        self.assertEqual(self.project.results.count(), 2)
        self.assertEqual(self.project.comparisons.count(), 1)
        self.assertEqual(self.client.get(self.detail).context["comparisons"][0].url, url)
        self.client.post(self.detail, {"action": "results", "item": a})
        self.assertFalse(self.project.comparisons.exists())
        self.assertEqual(CalculationResult.objects.count(), 2)
        other = make_table(None)
        other.temperature += 10
        other.save()
        url = reverse("compare_isotherms", args=[other.pk]) + f"?second={self.table.pk}&ordered=yes"
        self.assertRedirects(self.client.post(url, {"project": self.project.pk}), self.detail)
        self.assertEqual(self.client.get(self.detail).context["comparisons"][0].url, url)
        other.delete()
        self.assertContains(self.client.get(self.detail), "Один из источников больше недоступен.")

    def test_custom_report(self):
        result = CalculationResult.objects.get(pk=self.calculate())
        result.converged = False
        result.save()
        url = reverse("result_export", args=[result.pk])
        options = dict(format="docx", custom="1", layout="compact", digits="4", lang="en")
        with ZipFile(BytesIO(self.client.get(url, options).content)) as report:
            self.assertNotIn("word/media/fit.png", report.namelist())
            document = report.read("word/document.xml").decode()
            ElementTree.fromstring(document)
            self.assertIn(f">{result.param_a:.4g}<", document)
            self.assertIn("Iteration limit reached", document)
            self.assertEqual(document.count("<w:tbl>"), 1)
            self.assertIn('w:after="15"', document)
        options.update(format="zip", section="measurements")
        with ZipFile(BytesIO(self.client.get(url, options).content)) as archive:
            self.assertIn("results.csv", archive.namelist())
            with ZipFile(BytesIO(archive.read("report.docx"))) as report:
                self.assertIn(b"Measurements", report.read("word/document.xml"))
                self.assertNotIn("word/media/fit.png", report.namelist())
