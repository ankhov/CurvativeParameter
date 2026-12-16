from datetime import timedelta
from io import StringIO
from uuid import uuid4

from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from main.models import FitEvent


@override_settings(FIT_ANALYTICS=True)
class FitAnalyticsTests(TestCase):
    def test_collection_notice(self):
        url = reverse("data_info")
        self.assertContains(self.client.get(url), "Сбор событий включён")
        with override_settings(FIT_ANALYTICS=False):
            self.assertContains(self.client.get(url), "Сбор событий быстрого подбора отключён")

    def test_pruning_requires_an_explicit_policy_and_apply(self):
        for _ in range(2):
            FitEvent.objects.create(journey=uuid4(), action_id=uuid4(), scenario="own", event="open")
        oldest, newest = FitEvent.objects.order_by("pk")
        FitEvent.objects.filter(pk=oldest.pk).update(created_at=timezone.now() - timedelta(days=31))
        output = StringIO()
        call_command("prune_fit_events", days=30, stdout=output)
        self.assertIn("action=preview count=1", output.getvalue())
        self.assertEqual(FitEvent.objects.count(), 2)
        with self.assertRaises(CommandError):
            call_command("prune_fit_events", days=0, apply=True)
        call_command("prune_fit_events", days=30, apply=True, stdout=output)
        self.assertEqual(FitEvent.objects.get(), newest)

    def test_own_journey(self):
        url = reverse("quick_fit")
        opened = self.client.get(url, {"new": 1, "utm_source": "telegram", "utm_medium": "chat", "utm_campaign": "demo"})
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
        report = StringIO()
        call_command("fit_funnel", "--by-utm", stdout=report)
        self.assertIn("own [demo / telegram / chat]", report.getvalue())
        self.assertIn("сохранено 100.0%", report.getvalue())

    def test_unknown_or_later_tags_do_not_change_opening(self):
        url = reverse("quick_fit")
        self.client.get(url, {"utm_campaign": "private", "utm_medium": "chat", "utm_source": "telegram"})
        self.client.get(url, {"utm_campaign": "demo", "utm_medium": "qr", "utm_source": "presentation"})
        opened = FitEvent.objects.get(event="open")
        self.assertEqual((opened.utm_source, opened.utm_medium, opened.utm_campaign), ("", "", ""))

    def test_example_reload_and_disabled_collection(self):
        self.client.get(reverse("quick_fit"))
        self.client.get(reverse("quick_fit"))
        self.assertEqual(list(FitEvent.objects.order_by("id").values_list("event", flat=True)), ["open", "success"])
        with override_settings(FIT_ANALYTICS=False):
            form = self.client.get(reverse("quick_fit"), {"new": 1})
            self.assertFalse(form.context["fit_action"])
            self.assertEqual(FitEvent.objects.count(), 2)
