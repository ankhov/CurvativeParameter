"""Optional Chrome checks. Run with python manage.py test main.tests.browser."""
from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.urls import reverse
from playwright.sync_api import sync_playwright

from .test_web import make_table


class WorkspaceBrowserTests(StaticLiveServerTestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("researcher")
        self.table = make_table(user)
        self.client.force_login(user)
        playwright = sync_playwright().start()
        self.addCleanup(playwright.stop)
        self.browser = playwright.chromium.launch(channel="chrome")
        self.addCleanup(self.browser.close)

    def page(self, width, language="ru"):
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

    def test_satin_cursor_follows_theme_and_preserves_interactions(self):
        page = self.page(1320)
        page.emulate_media(color_scheme="light")
        page.goto(self.live_server_url + reverse("quick_fit"))

        def cursor(selector):
            return page.locator(selector).first.evaluate("el => getComputedStyle(el).cursor")

        for theme in ("light", "dark"):
            if theme == "dark":
                page.click("[data-theme-toggle]")
            self.assertIn(f"satin-{theme}.svg", cursor("main"))
            self.assertIn("5 2", cursor("main"))
            self.assertEqual(cursor("#fit-temp"), "text")
            self.assertEqual(cursor("#fit-points"), "text")
            self.assertEqual(cursor("a.brand"), "pointer")
            self.assertEqual(cursor("#quick-form button[type=submit]"), "pointer")
            loaded = page.evaluate("""async () => {
                const image = new Image();
                image.src = getComputedStyle(document.body).cursor.split('"')[1];
                await image.decode();
                return [image.naturalWidth, image.naturalHeight];
            }""")
            self.assertEqual(loaded, [28, 28])
        page.emulate_media(forced_colors="active")
        self.assertNotIn("satin-", cursor("main"))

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
                    self.assertNotIn("satin-", page.locator("main").evaluate("el => getComputedStyle(el).cursor"))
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
