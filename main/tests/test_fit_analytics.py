from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from main.models import FitEvent


@override_settings(FIT_ANALYTICS=True)
class FitAnalyticsTests(TestCase):
    def test_own_journey(self):
        url = reverse("quick_fit")
        opened = self.client.get(url, {"new": 1})
        self.client.get(url, {"new": 1})
        invalid = {"fit_action": opened.context["fit_action"], "temperature": "-1"}
        error = self.client.post(url, invalid)
        self.client.post(url, invalid)
        points = {"temperature": "298.15", "points": "0.2;320\n0.5;500", "solution": "private"}
        result = self.client.post(url, {**points, "fit_action": error.context["fit_action"]})
        token = result.context["fit_action"]
        self.client.post(url, {**points, "fit_action": token, "output": "csv"})
        transfer = self.client.get(reverse("quick_fit_transfer"), {"fit_action": token})
        self.client.force_login(User.objects.create_user("researcher"))
        self.client.post(transfer.url, {**points, "title": "private"})
        events = FitEvent.objects.order_by("id")
        self.assertEqual(list(events.values_list("event", flat=True)),
                         ["open", "failure", "success", "export", "transfer", "save"])
        self.assertEqual(events.values("journey").distinct().count(), 1)
        self.assertEqual(set(events.values_list("scenario", flat=True)), {"own"})
        self.assertNotIn("private", str(list(events.values())))

    def test_example_reload_and_disabled_collection(self):
        self.client.get(reverse("quick_fit"))
        self.client.get(reverse("quick_fit"))
        self.assertEqual(list(FitEvent.objects.order_by("id").values_list("event", flat=True)), ["open", "success"])
        with override_settings(FIT_ANALYTICS=False):
            form = self.client.get(reverse("quick_fit"), {"new": 1})
            self.assertFalse(form.context["fit_action"])
            self.assertEqual(FitEvent.objects.count(), 2)
