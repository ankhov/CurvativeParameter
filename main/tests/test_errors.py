from unittest.mock import patch

from django.core.exceptions import PermissionDenied, SuspiciousOperation
from django.http import HttpResponse
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse

from main.errors import server_error


@override_settings(DEBUG=False)
class ErrorPageTests(TestCase):
    def check_page(self, response, status):
        self.assertContains(response, f"{status} · ", status_code=status)
        self.assertTemplateUsed(response, "error.html")
        self.assertNotIn(b"private-marker", response.content)
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_missing_page_and_api(self):
        for debug in (False, True):
            with self.settings(DEBUG=debug):
                self.check_page(self.client.get("/private-marker/"), 404)
                api = self.client.get("/api/missing/")
                self.assertEqual(api.status_code, 404)
                self.assertIn("error", api.json())

    def test_error_page_respects_language_and_has_a_way_home(self):
        self.client.cookies["django_language"] = "en"
        missing = self.client.get("/private-marker/")
        self.check_page(missing, 404)
        self.assertContains(missing, "Page not found", status_code=404)
        self.assertContains(missing, f'href="{reverse("home")}"', status_code=404)
        with patch("main.views.render", return_value=HttpResponse(status=503)):
            busy = self.client.get(reverse("data_info"))
        self.check_page(busy, 503)
        self.assertContains(busy, "Try again", status_code=503)

    def test_forbidden_and_invalid_request(self):
        for exception, status in [(PermissionDenied, 403), (SuspiciousOperation, 400)]:
            with patch("main.views.render", side_effect=exception("private-marker")):
                self.check_page(self.client.get(reverse("data_info")), status)

    def test_csrf_and_wrong_method(self):
        client = Client(enforce_csrf_checks=True)
        csrf = client.post(reverse("login"), {"password": "private-marker"})
        self.check_page(csrf, 403)
        self.assertContains(csrf, "Открыть форму", status_code=403)
        self.assertIn("error", client.post(reverse("api_calculate")).json())
        wrong = self.client.get(reverse("pressure_check"))
        self.check_page(wrong, 405)
        self.assertEqual(wrong["Allow"], "POST")
        self.assertContains(wrong, "К быстрому подбору", status_code=405)

    @override_settings(LOGIN_PER_MINUTE=0)
    def test_limits(self):
        url = reverse("login")
        self.check_page(self.client.post(url, CONTENT_LENGTH=""), 411)
        self.check_page(self.client.post(url, CONTENT_LENGTH="3000000"), 413)
        with patch("main.security.rate_limit", return_value=True):
            busy = self.client.post(url, {"username": "private-marker"})
        self.check_page(busy, 429)
        self.assertEqual(busy["Retry-After"], "60")

    def test_expired_session_keeps_api_response_in_json(self):
        for path in ("/api/calculate/", "/api/crosscheck/", "/api/datasets/1/evaluate/"):
            with self.subTest(path=path):
                response = self.client.post(path, {"x": "1"})
                self.assertEqual(response.status_code, 401)
                self.assertIn("Войдите", response.json()["error"])
                self.assertNotIn("Location", response)

    def test_other_http_errors_preserve_status_and_headers(self):
        for status in (408, 414, 431, 502, 503, 504, 507):
            with self.subTest(status=status):
                original = HttpResponse("private-marker", status=status, headers={"Retry-After": "90"})
                with patch("main.views.render", return_value=original):
                    response = self.client.get(reverse("data_info"))
                self.check_page(response, status)
                self.assertEqual(response["Retry-After"], "90")
                self.assertEqual(int(response["Content-Length"]), len(response.content))

    def test_internal_error_is_safe_and_does_not_require_database(self):
        with patch("main.views.render", side_effect=RuntimeError("private-marker")):
            response = Client(raise_request_exception=False).get(reverse("data_info"))
        self.check_page(response, 500)
        self.assertContains(response, "Повторить попытку", status_code=500)
        with self.assertNumQueries(0):
            post = server_error(RequestFactory().post("/"))
        self.assertNotContains(post, "Повторить попытку", status_code=500)
