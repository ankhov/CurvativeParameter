"""Optional Chrome checks. Run with python manage.py test main.tests.browser."""
from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.urls import reverse
from playwright.sync_api import sync_playwright

from main.models import CalculationResult
from .test_web import make_table


class WorkspaceBrowserTests(StaticLiveServerTestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("researcher")
        self.table = make_table(user)
        self.client.force_login(user)

    def page(self, width, language="ru"):
        if not hasattr(self, "browser"):
            playwright = sync_playwright().start()
            self.addCleanup(playwright.stop)
            self.browser = playwright.chromium.launch(channel="chrome")
            self.addCleanup(self.browser.close)
        page = self.browser.new_page(viewport={"width": width, "height": 840}, has_touch=width < 600)
        page.set_default_timeout(7000)
        page.context.add_cookies([
            {"name": "sessionid", "value": self.client.cookies["sessionid"].value, "url": self.live_server_url},
            {"name": "django_language", "value": language, "url": self.live_server_url},
        ])
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(self.assertEqual, errors, [])
        return page

    def assert_fits(self, page):
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url)

    @staticmethod
    def geometry(page, selector):
        return page.locator(selector).evaluate(
            "el => [el.getBoundingClientRect().top + scrollY, el.offsetWidth, el.offsetHeight]"
        )

    def test_controls_and_recovery_links(self):
        for width, language in [(1320, "ru"), (390, "en")]:
            with self.subTest(width=width):
                page = self.page(width, language)
                page.goto(self.live_server_url + reverse("calculate") + f"?dataset={self.table.pk}")
                self.assert_fits(page)
                method = page.locator("#method")
                self.assertEqual(self.geometry(page, "#method")[2], self.geometry(page, "#calc-submit")[2])
                if width == 1320:
                    method.focus()
                    for key in ("Space", "Home", "Enter"):
                        page.keyboard.press(key)
                    self.assertEqual(method.input_value(), "gauss")
                else:
                    self.assertFalse(method.locator("button").count())
                page.goto(self.live_server_url + reverse("quick_fit"))
                self.assert_fits(page)
                before = self.geometry(page, "[data-edit]")
                page.fill("#fit-temp", "293")
                self.assertEqual(before, self.geometry(page, "[data-edit]"))
                page.click("[data-edit]")
                self.assertTrue(page.locator("dialog.point-modal").is_visible())
                page.keyboard.press("Escape")
                self.assertEqual(page.goto(self.live_server_url + "/missing-page/").status, 404)
                self.assert_fits(page)
                self.assertEqual(page.locator(".error-actions .btn--primary").get_attribute("href"), reverse("home"))
                page.close()

    def test_history_back_link_keeps_filters(self):
        for _ in range(25):
            response = self.client.post(reverse("api_calculate"), {"dataset": self.table.pk, "method": "gradient"})
            self.assertEqual(response.status_code, 200)
        page = self.page(1320)
        page.goto(self.live_server_url + reverse("result_list"))
        self.assertTrue(page.locator(".history-tools [name=temperature]").count())
        page.fill("[name=q]", "Ethanol")
        page.fill("[name=temperature]", "278,15")
        page.select_option("[name=order]", "old")
        page.click(".history-tools button[type=submit]")
        page.click('a:has-text("Далее")')
        second = page.url
        page.locator(".history-list .row-link").first.click()
        page.click(".breadcrumbs a")
        self.assertEqual(page.url, second)
        self.assertEqual(page.locator(".history-list tbody tr").count(), 5)
        page.set_viewport_size({"width": 390, "height": 820})
        self.assert_fits(page)
        page.set_viewport_size({"width": 320, "height": 720})
        kind = page.locator(".history-tools [name=kind] selectedcontent")
        if kind.count():
            self.assertTrue(kind.evaluate("field => field.scrollWidth <= field.clientWidth"))

    def test_unconverged_fit_keeps_warning_when_opening_conversion(self):
        response = self.client.post(reverse("api_calculate"), dict(
            mode="energy", method="gradient", temperature="298.15", points="0.2;320\n0.5;500\n0.8;320"))
        pk = response.json()["result_id"]
        CalculationResult.objects.filter(pk=pk).update(converged=False)
        page = self.page(1320)
        page.goto(self.live_server_url + reverse("result_detail", args=[pk]))
        note = page.inner_text("#single-panel-fit .chart-note")
        self.assertIn("0,2", note)
        self.assertIn("0,8", note)
        page.click(".result-actions a[href*='crosscheck']")
        self.assertIn("лимит итераций", page.inner_text("#cross-form").lower())
        page.fill("[name=a12]", "0.8")
        self.assertNotIn("лимит итераций", page.inner_text("#cross-form").lower())

    def test_chart_library_failure_leaves_csv_available(self):
        page = self.page(390, "en")
        page.route("**/plotly-basic*.js*", lambda route: route.abort())
        page.goto(self.live_server_url + reverse("calculate") + f"?dataset={self.table.pk}")
        page.click("#calc-submit")
        page.wait_for_selector("#single-panel-fit .chart-failed")
        self.assertFalse(page.locator("#calc-output .pending").count())
        with page.expect_download() as download:
            page.click(".result-actions a[href*='export.csv']")
        self.assertIn("converged=", download.value.path().read_text(encoding="utf-8-sig"))
        self.assertFalse(page.locator("[data-download]:enabled:visible").count())

    def test_retry_after_offline_and_sign_in_in_another_tab(self):
        owner = self.table.owner
        owner.set_password("browser-fixture")
        owner.save()
        self.client.force_login(owner)
        page = self.page(390)
        page.goto(self.live_server_url + reverse("calculate"))
        page.select_option("#dataset", "")
        page.fill("[name=temperature]", "298,15")
        points = "0.2;320\n0.5;500\n0.8;320"
        page.fill("[name=points]", points)
        page.context.set_offline(True)
        page.wait_for_selector("#offline-notice")
        page.click("#calc-submit")
        page.wait_for_selector("[data-retry]")
        page.context.set_offline(False)
        page.context.clear_cookies(name="sessionid")
        page.click("[data-retry]")
        page.wait_for_selector("#session-notice")
        with page.expect_popup() as popup:
            page.click("#session-notice a")
        login = popup.value
        login.fill("[name=username]", owner.username)
        login.fill("[name=password]", "browser-fixture")
        login.click(".auth button[type=submit]")
        login.wait_for_url(self.live_server_url + "/", timeout=7000)
        login.close()
        self.assertEqual(page.input_value("[name=points]"), points)
        page.click("[data-retry]")
        page.wait_for_selector("#result-units")
        self.assertTrue(page.locator("#session-notice").is_hidden())
        self.assertTrue(page.locator("#offline-notice").is_hidden())

    def test_retry_after_committed_response_is_lost(self):
        page = self.page(1320)
        page.goto(self.live_server_url + reverse("calculate") + f"?dataset={self.table.pk}")
        url = self.live_server_url + reverse("api_calculate")
        committed = []

        def lose_response(route):
            committed.append(route.fetch().json()["result_id"])
            route.abort("connectionreset")

        page.route(url, lose_response, times=1)
        page.click("#calc-submit")
        page.wait_for_selector("[data-retry]")
        self.assertFalse(page.locator("#calc-output .pending").count())
        with page.expect_response(url) as retry:
            page.click("[data-retry]")
        self.assertEqual(retry.value.json()["result_id"], committed[0])
        page.wait_for_selector("#result-units")
        with page.expect_response(url) as fresh:
            page.click("#calc-submit")
        self.assertNotEqual(fresh.value.json()["result_id"], committed[0])
        page.goto(self.live_server_url + reverse("result_list"))
        self.assertEqual(page.locator(".history-list tbody tr").count(), 2)

    def test_edit_during_evaluation_does_not_restore_old_curve(self):
        page = self.page(1320)
        page.goto(self.live_server_url + reverse("dataset_detail", args=[self.table.pk]))
        page.click(".dataset-disclosure:has(#eval-form) summary")
        page.fill("#a12", "2.31")
        page.fill("#a21", "1.2")
        before = self.geometry(page, "#eval-submit")
        initial = page.inner_text("#eval-caption")

        # Hold the first response until the second model has been drawn.
        url = self.live_server_url + reverse("api_evaluate", args=[self.table.pk])
        held = []
        page.route(url, lambda route: held.append((route, route.fetch())), times=1)
        with page.expect_request(url):
            page.click("#eval-submit")
        page.fill("#a12", "1.775")
        page.click("#eval-submit")
        page.wait_for_selector("#eval-output .stats")
        current = page.inner_text("#eval-caption")
        self.assertIn("1,775", current)
        self.assertEqual(before, self.geometry(page, "#eval-submit"))
        route, response = held.pop()
        with page.expect_event("requestfinished", predicate=lambda request: request == route.request):
            route.fulfill(response=response)
        page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        self.assertEqual(page.inner_text("#eval-caption"), current)
        page.fill("#a12", "1.25")
        self.assertEqual(page.inner_text("#eval-caption"), initial)
        self.assertFalse(page.locator("#eval-output .stats").count())
