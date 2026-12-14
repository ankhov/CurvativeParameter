from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from main.models import Table, CalculationResult


class SearchIndexTests(TestCase):
    def test_personal_results_are_private(self):
        for name in ("alice", "bob"):
            user = get_user_model().objects.create_user(name)
            Table.objects.create(owner=user, title=name, temperature=300)
            CalculationResult.objects.create(user=user, title=name, algorithm="Gauss",
                param_a=1, param_b=2, iterations=2, exec_time=0.1, table_data=[])
        url = reverse("search_index")
        guest = self.client.get(url)
        self.assertNotContains(guest, "bob")
        self.assertNotContains(guest, "alice")
        self.client.force_login(get_user_model().objects.get(username="alice"))
        response = self.client.get(url)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertNotContains(response, "bob")
        self.assertContains(response, "alice", count=2)
