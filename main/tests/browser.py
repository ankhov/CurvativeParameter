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

    def test_unified_calculation(self):
        page = self.page(1320)
        page.goto(self.live_server_url + reverse("quick_fit"))
        page.wait_for_selector("#fit-plot .point")
        self.assertEqual(page.input_value("#method"), "least_squares")
        page.click("#fit-figure")
        page.wait_for_selector("[data-format=pdf]:enabled")
        self.assertEqual(page.locator("[data-format]").count(), 3)
        page.evaluate("""() => {
            const append = Element.prototype.append;
            document.querySelector(".figure-settings").append = function(frame) {
                append.call(this, frame);
                frame.contentWindow.print = () => {
                    window.printed = frame.contentDocument.querySelector("img").src;
                };
            };
        }""")
        page.click("[data-format=pdf]")
        page.wait_for_function("window.printed && window.printed === document.querySelector('.figure-paper img').src")
        page.keyboard.press("Escape")
        page.select_option("#dataset", str(self.table.pk))
        page.click("#calc-submit")
        page.wait_for_selector("#fit-plot .point")
        self.assertTrue(page.is_visible("#direct-note"))
        page.select_option("#method", "all")
        with page.expect_response(self.live_server_url + reverse("api_calculate")) as response:
            page.click("#calc-submit")
        page.wait_for_selector("#calc-output [data-figure]")
        result = response.value.json()
        self.assertEqual(len(result["runs"]), 5)
        self.assertTrue(result["result_id"])
        self.assert_fits(page)

    def test_home_droplets(self):
        page = self.page(1320)
        page.goto(self.live_server_url + reverse("home"))
        canvas = page.locator(".liquid canvas")
        canvas.wait_for()
        box = canvas.bounding_box()
        unit = min(box["width"], box["height"])/2
        for x, y in [(-.24, -.24), (.39, .38)]:
            page.mouse.move(box["x"]+box["width"]/2+x*unit, box["y"]+box["height"]/2-y*unit)
            page.wait_for_selector('canvas[style*="cursor: grab"]')
            page.mouse.down()
            self.assertEqual(canvas.evaluate("el => el.style.cursor"), "grabbing")
            page.mouse.move(box["x"]-30, box["y"]+50, steps=8)
            self.assertEqual(canvas.evaluate("el => el.style.cursor"), "grabbing")
            page.mouse.up()
            self.assertEqual(canvas.evaluate("el => el.style.cursor"), "")
        page.click(".liquid button")
        self.assertTrue(page.is_visible(".liquid button.paused"))

    def test_home_tour(self):
        page = self.page(1320, "en")
        page.context.clear_cookies(name="sessionid")
        page.goto(self.live_server_url + reverse("home"))
        page.click(".home-secondary")
        page.locator("#measurements").evaluate("""el => new Promise(resolve => {
            const done = () => Math.abs(el.getBoundingClientRect().top -
                document.querySelector('.topbar').getBoundingClientRect().bottom) < 2;
            if (done()) resolve();
            else document.addEventListener("scrollend", resolve, {once: true});
        })""")
        self.assertAlmostEqual(page.locator("#measurements").bounding_box()["y"],
                               page.locator(".topbar").bounding_box()["height"], delta=1)
        self.assertEqual(page.locator(".observations circle").count(), 16)
        page.emulate_media(reduced_motion="reduce")
        for index, anchor in enumerate(("fitting", "explore", "compare", "publish"), 1):
            page.click(f'.story-stage a[href="#{anchor}"]')
            page.wait_for_selector(f'.story[data-step="{index}"]')
            self.assert_fits(page)
            if anchor == "explore":
                original = page.inner_text("#story-rmse")
                page.locator("#story-a").press("End")
                page.locator("#story-b").press("End")
                self.assertNotEqual(page.inner_text("#story-rmse"), original)
                self.assertGreater(page.locator(".trial").evaluate("el=>el.getBBox().y"), 49)
                page.click(".story-lab button")
                self.assertEqual(page.inner_text("#story-rmse"), "32.59")
            elif anchor == "compare":
                self.assertEqual(page.locator("#convergence path:visible").count(), 5)
                first = page.locator("[data-method]").first
                first.press("Enter")
                self.assertEqual(first.get_attribute("aria-pressed"), "true")
                self.assertIn("32.593", page.inner_text("#method-result"))
                first.press("Enter")
                self.assertEqual(first.get_attribute("aria-pressed"), "false")
                self.assertTrue(page.locator("#method-hint").is_visible())
        page.click("#publish a")
        page.wait_for_selector("#fit-plot .point")
        self.assertIn("1-Chlorobutane", page.input_value("#fit-system"))

    def test_publication_figure(self):
        from xml.etree import ElementTree

        result = self.client.post(reverse("api_calculate"), {
            "dataset": self.table.pk, "method": "gradient",
        }).json()
        page = self.page(1060, "en")
        page.goto(self.live_server_url + reverse("result_detail", args=[result["result_id"]]))
        chart = page.locator("#single-panel-fit .js-plotly-plot")
        chart.wait_for()
        page.click("[data-theme-toggle]")
        chart.evaluate("el => Plotly.relayout(el, {'xaxis.range': [.2, .7]})")
        page.click("[data-figure]")
        dialog = page.locator(".figure-settings")
        dialog.locator("[name=styleMode]").select_option("mono")
        dialog.locator("[name=font]").select_option("24")
        dialog.locator("[name=grid]").uncheck()
        with page.expect_download() as download:
            dialog.locator("[data-format=svg]").click()
        svg = ElementTree.parse(download.value.path()).getroot()
        self.assertEqual(svg.get("width"), "1400")
        self.assertIn("24px", ElementTree.tostring(svg, encoding="unicode"))
        self.assertTrue(any("js-line" in e.get("class", "") for e in svg.iter()))
        self.assertFalse(any("xgrid" in e.get("class", "") for e in svg.iter()))
        ticks = [float(e[0].text.replace(",", ".")) for e in svg.iter() if e.get("class") == "xtick"]
        self.assertGreater(len(ticks), 1)
        self.assertTrue(all(.2 <= x <= .7 for x in ticks))
        with page.expect_download() as png:
            dialog.locator("[data-format=png]").click()
        self.assertEqual(png.value.path().read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        dialog.locator("[data-apply]").click()
        self.assertEqual(chart.evaluate("el => el.layout.xaxis.range"), [.2, .7])
        self.assertFalse(chart.evaluate("el => el.layout.xaxis.showgrid"))
        page.goto(self.live_server_url + reverse("quick_fit"))
        page.wait_for_selector("#fit-plot .point")
        self.assert_fits(page)
        page.click("#fit-figure")
        self.assertEqual(dialog.locator("[name=styleMode]").input_value(), "mono")
        dialog.locator("[data-format=svg]:enabled").wait_for()
        dialog.locator("[data-default]").click()
        self.assertIsNone(page.locator("#fit-plot").evaluate("el => el.layout.xaxis.showgrid"))
        page.goto(self.live_server_url + reverse("dataset_create"))
        page.fill("#id_points", "0.2;300\n0.4;500\n0.9;150")
        page.hover("#preview-chart .nsewdrag")
        page.click('#preview-chart [data-title="Export"]')
        dialog.locator("[data-format=svg]:enabled").wait_for()

    def test_single_run_drag_zoom_follows_tabs(self):
        result = self.client.post(reverse("api_calculate"), {
            "dataset": self.table.pk, "method": "gradient",
        }).json()
        page = self.page(1320, "en")
        page.goto(self.live_server_url + reverse("result_detail", args=[result["result_id"]]))
        area = page.locator("#single-panel-fit .nsewdrag")
        area.scroll_into_view_if_needed()
        box = area.bounding_box()
        x, y = box["x"], box["y"]
        page.mouse.move(x + box["width"] * .3, y + box["height"] * .2)
        page.mouse.down()
        page.mouse.move(x + box["width"] * .7, y + box["height"] * .8, steps=10)
        page.mouse.up()
        page.wait_for_selector("[data-x-range]:not(:empty)")
        zoom = page.locator("#single-panel-fit .chart").evaluate("el => el.layout.xaxis.range")
        self.assertLess(zoom[1] - zoom[0], .5)
        page.click("#single-tab-residuals")
        self.assertEqual(page.locator("#single-panel-residuals .chart").evaluate("el => el.layout.xaxis.range"), zoom)
        page.get_by_role("button", name="Reset zoom", exact=True).click()
        page.click("#single-tab-fit")
        self.assertEqual(page.inner_text("[data-x-range]"), "")

    def test_table_point_and_residual_share_selection(self):
        result = self.client.post(reverse("api_calculate"), {
            "dataset": self.table.pk, "method": "gradient",
        }).json()
        page = self.page(1320)
        page.goto(self.live_server_url + reverse("result_detail", args=[result["result_id"]]))
        page.wait_for_selector("#single-panel-fit .js-plotly-plot")
        buttons = page.locator("[data-pick-point]")
        self.assertGreater(buttons.count(), 2)
        fit = page.locator("#single-panel-fit .chart")
        fit.evaluate("el => Plotly.relayout(el, {'xaxis.range': [0.91, 0.96]})")
        buttons.nth(2).press("Enter")
        left, right = fit.evaluate("el => el.layout.xaxis.range")
        self.assertAlmostEqual(right - left, .05)
        self.assertAlmostEqual((left + right) / 2, float(buttons.nth(2).inner_text().replace(",", ".")), places=3)
        page.click("[data-reset-zoom]")
        self.assertEqual(buttons.nth(2).get_attribute("aria-pressed"), "true")
        self.assertTrue(page.locator("[data-point-info]").is_visible())
        page.click("#single-tab-residuals")
        chart = page.locator("#single-panel-residuals .chart")
        self.assertEqual(chart.evaluate("el => el.data[0].marker.size[2]"), 15)
        chart.locator(".points .point").first.click(force=True)
        page.wait_for_selector("[data-pick-point][aria-pressed=true]")
        self.assertEqual(buttons.first.get_attribute("aria-pressed"), "true")
        page.select_option("#result-units", index=1)
        self.assertEqual(buttons.first.get_attribute("aria-pressed"), "true")
        page.click("[data-show-row]")
        self.assertTrue(buttons.first.evaluate("el => el === document.activeElement"))
        page.click("[data-clear-point]")
        self.assertFalse(page.locator(".active-point").count())
        page.click(".worst-point")
        self.assertEqual(page.locator(".active-point").count(), 1)

    def test_pressure_grid_sort_and_row_limit(self):
        page = self.page(1320)
        page.goto(self.live_server_url + reverse("calculate") + "?mode=pressure")
        page.select_option("#dataset", "")
        area = page.locator("#calc-form textarea[name=points]")
        area.fill("0.8;2\n0.2;4\n0;5\n1;1")
        page.click("[data-edit]")
        cells = page.locator(".point-grid input")
        cells.first.fill("0,75")
        page.click(".point-modal button:has-text('По x₂')")
        self.assertEqual(cells.first.input_value(), "0")
        self.assertEqual(cells.nth(4).input_value(), "0,75")
        cells.nth(1).fill("-1")
        self.assertTrue(page.locator("[data-apply-points]").is_disabled())
        page.keyboard.press("Control+z")
        self.assertTrue(page.locator("[data-apply-points]").is_enabled())
        cells.first.evaluate("""el => {
            const data = new DataTransfer();
            data.setData("text/plain", Array(501).fill("0.4\\t5").join("\\n"));
            el.dispatchEvent(new ClipboardEvent("paste", {clipboardData:data, cancelable:true}));
        }""")
        self.assertEqual(cells.count(), 8)
        self.assertIn("500", page.inner_text(".point-modal [role=status]"))
        page.click("[data-apply-points]")
        self.assertEqual(area.input_value(), "0;5\n0.2;4\n0,75;2\n1;1")

    def test_point_grid_repairs_values_without_changing_source_on_cancel(self):
        page = self.page(1320, "en")
        page.goto(self.live_server_url + reverse("quick_fit"))
        area = page.locator("#fit-points")
        original = "x2;GE\n0.1;100\n0.1;240\n0.8;bad"
        area.fill(original)
        page.click("[data-edit]")
        grid = page.locator(".point-grid")
        self.assertEqual(grid.locator(".bad").count(), 3)
        grid.locator("input").nth(2).fill("0.5")
        grid.locator("input").nth(5).fill("320")
        self.assertTrue(page.locator("[data-apply-points]").is_enabled())
        page.keyboard.press("Escape")
        self.assertEqual(area.input_value(), original)

    def test_auto_import_editor(self):
        page = self.page(1320)
        page.goto(self.live_server_url + reverse("dataset_create"))
        page.fill("#id_points", "x1;GE kJ/mol\n0.8;0.3\n0.6;0.5\n0.1;0.15")
        page.wait_for_selector("#preview-chart .point")
        self.assertIn("kJ/mol", page.inner_text("#import-notice"))
        self.assertEqual(page.locator("#preview-chart").evaluate("el => el.data.at(-1).y"), [300, 500, 150])
        page.click("[data-edit]")
        self.assertEqual(page.locator(".point-grid input").nth(1).input_value(), "300")
        page.click("[data-apply-points]")
        self.assertEqual(page.input_value("#composition-basis"), "x1")
        self.assertTrue(page.input_value("#id_points").startswith("0.8;300"))

    def test_quick_guide_and_exploration(self):
        page = self.page(1320, "en")
        page.goto(self.live_server_url + reverse("quick_fit"))
        page.click("#start-guide")
        page.click("[data-next]")
        page.click("[data-next]")
        page.wait_for_selector("#fit-lab")
        chart = page.locator("#fit-plot")
        baseline = chart.evaluate("el => el.data[1].y")
        original = page.inner_text("#lab-error")
        page.locator("#lab-a12").press("ArrowRight")
        page.evaluate("() => new Promise(resolve => requestAnimationFrame(resolve))")
        moved = chart.evaluate("el => el.data[2].y")
        self.assertNotEqual(moved, baseline)
        self.assertEqual(chart.evaluate("el => el.data[1].y"), baseline)
        self.assertEqual((moved[0], moved[-1]), (0, 0))
        self.assertNotEqual(page.inner_text("#lab-error"), original)
        page.click("#lab-reset")
        self.assertEqual(page.inner_text("#lab-error"), original)
        page.click("[data-next]")
        self.assertTrue(page.is_hidden("#fit-lab"))
        page.click("[data-next]")
        page.click("[data-next]")
        self.assertTrue(page.is_hidden("#fit-guide"))
        self.assertEqual(page.locator("[data-plot=curve]").get_attribute("aria-pressed"), "true")
        page.hover("[data-theme-toggle]")
        page.wait_for_selector("#control-hint")
        page.keyboard.press("Escape")
        self.assertTrue(page.is_hidden("#control-hint"))
        self.assert_fits(page)

    def test_x1_input_and_preview(self):
        page = self.page(1320)
        url = self.live_server_url + reverse("dataset_create")
        page.goto(url)
        page.select_option("#composition-basis", "x1")
        page.fill("#id_points", "x1;GE\n0.8;300\n0.6;500\n0.1;150")
        page.wait_for_selector("#preview-chart .point")
        xs = page.locator("#preview-chart").evaluate("el => el.data.at(-1).x")
        self.assertEqual(len(xs), 3)
        for actual, expected in zip(xs, [0.2, 0.4, 0.9]):
            self.assertAlmostEqual(actual, expected)
        page.click("[data-edit]")
        self.assertEqual(page.locator(".point-grid strong").first.inner_text(), "x₁")
        self.assertEqual(page.locator(".point-grid input").first.input_value(), "0.8")
        page.click("[data-apply-points]")
        self.assertTrue(page.input_value("#id_points").startswith("0.8;300"))
        page.goto(url)
        page.click("[data-restore]")
        self.assertEqual(page.input_value("#composition-basis"), "x1")
        page.fill("#id_points", "x2;GE\n0.2;100\n0.3;200")
        page.wait_for_selector("#preview-issues:not([hidden])")
        self.assertIn("Заголовок", page.inner_text("#preview-issues"))

    def test_point_grid_paste_navigation_and_history(self):
        page = self.page(1320)
        page.goto(self.live_server_url + reverse("quick_fit"))
        area = page.locator("#fit-points")
        original = "0.2;120\n0.4;140\n0.6;150"
        area.fill(original)
        page.click("[data-edit]")
        grid = page.locator(".point-grid")
        cells = grid.locator("input")

        def paste(cell, text):
            cell.focus()
            cell.evaluate("""(el, text) => {
                const data = new DataTransfer();
                data.setData("text/plain", text);
                el.dispatchEvent(new ClipboardEvent("paste", {clipboardData:data, cancelable:true}));
            }""", text)

        paste(cells.nth(1), "101,5\r\n202,5\r\n")
        self.assertEqual(cells.nth(3).input_value(), "202,5")
        self.assertEqual(cells.nth(2).input_value(), "0.4")
        page.keyboard.press("Control+z")
        self.assertEqual(cells.nth(1).input_value(), "120")
        page.keyboard.press("Control+Shift+z")
        self.assertEqual(cells.nth(1).input_value(), "101,5")
        cells.nth(1).press("ArrowDown")
        self.assertTrue(cells.nth(3).evaluate("el => el === document.activeElement"))
        cells.nth(3).press("Tab")
        self.assertTrue(cells.nth(4).evaluate("el => el === document.activeElement"))
        paste(cells.nth(2), "0,2\t250\n0,8\t300")
        self.assertTrue(page.locator("[data-apply-points]").is_disabled())
        self.assertEqual(grid.locator(".bad").count(), 2)
        page.keyboard.press("Control+z")
        cells.nth(4).fill("0.7")
        self.assertTrue(page.locator("[data-redo]").is_disabled())
        self.assertEqual(area.input_value(), original)
        page.click("[data-apply-points]")
        self.assertIn("0.7;150", area.input_value())

    def test_saved_comparison_across_filters(self):
        for temperature in (290, 320):
            response = self.client.post(reverse("api_calculate"), dict(
                mode="energy", method="gradient", temperature=temperature,
                points=f"0.2;320\n0.5;{temperature * 2}\n0.8;320"))
            self.assertEqual(response.status_code, 200)
        page = self.page(1320)
        history = self.live_server_url + reverse("result_list")
        page.goto(history + "?temperature=290")
        page.check("[data-pick-run]")
        self.assertTrue(page.locator("#compare-picks .btn--primary").is_disabled())
        page.goto(history + "?temperature=320")
        page.check("[data-pick-run]")
        page.click("#compare-picks .btn--primary")
        page.wait_for_selector("#saved-comparison .js-line")
        self.assertEqual(page.locator(".saved-runs tbody tr").count(), 2)
        self.assertEqual(page.locator("#saved-comparison .point").count(), 6)
        page.uncheck("#show-measurements")
        page.wait_for_selector("#saved-comparison .point", state="detached")
        page.click("[data-theme-toggle]")
        self.assertEqual(page.locator("#saved-comparison .point").count(), 0)
        page.set_viewport_size({"width": 1024, "height": 820})
        self.assert_fits(page)
        page.click(".breadcrumbs a")
        self.assertEqual(page.url, history + "?temperature=320")
        self.assertTrue(page.locator("[data-pick-run]").is_checked())
        page.click("[data-clear-picks]")
        self.assertFalse(page.locator("[data-pick-run]").is_checked())

    def test_comparison_keeps_composition_zoom(self):
        result = self.client.post(reverse("api_calculate"), {
            "dataset": self.table.pk, "method": "all", "save_comparison": "1",
        }).json()
        page = self.page(1320)
        page.goto(self.live_server_url + reverse("result_detail", args=[result["result_id"]]))
        chart = page.locator(".chart-panel [role=tabpanel]:visible .chart")
        page.wait_for_selector("#compare-panel-fit .js-plotly-plot")
        chart.evaluate("el => Plotly.relayout(el, {'xaxis.range': [0.2, 0.6]})")
        page.check("[data-solid-lines]")
        self.assertTrue(chart.evaluate("el => el.data.filter(t => t.mode === 'lines').every(t => t.line.dash === 'solid')"))
        for tab in ("residuals", "difference", "fit"):
            page.click("#compare-tab-" + tab)
            self.assertEqual(chart.evaluate("el => el.layout.xaxis.range"), [0.2, 0.6])
        page.click(".method-bars button:first-child")
        self.assertEqual(chart.evaluate("el => el.layout.xaxis.range"), [0.2, 0.6])
        page.select_option("#result-units", index=1)
        page.click("[data-theme-toggle]")
        self.assertEqual(chart.evaluate("el => el.layout.xaxis.range"), [0.2, 0.6])
        self.assertIn("0,2", page.inner_text("[data-x-range]"))
        page.click("#compare-tab-convergence")
        self.assertEqual(chart.evaluate("el => el.layout.xaxis.type"), "log")
        page.click("#compare-tab-difference")
        page.click("[data-reset-zoom]")
        page.click("#compare-tab-fit")
        self.assertEqual(chart.evaluate("el => el.layout.xaxis.range"), [-0.02, 1.02])
        chart.evaluate("el => Plotly.relayout(el, {'xaxis.range[0]': 0.1, 'xaxis.range[1]': 0.45})")
        page.click("#compare-tab-residuals")
        self.assertEqual(chart.evaluate("el => el.layout.xaxis.range"), [0.1, 0.45])
        chart.evaluate("el => Plotly.relayout(el, {'xaxis.autorange': true})")
        page.click("#compare-tab-fit")
        self.assertEqual(chart.evaluate("el => el.layout.xaxis.range"), [-0.02, 1.02])

    def test_desktop_calculation_feedback_and_history(self):
        self.client.post(reverse("api_calculate"), {"dataset": self.table.pk, "method": "gradient_step"})
        CalculationResult.objects.update(converged=False)
        self.client.post(reverse("api_calculate"), {"dataset": self.table.pk, "method": "gauss"})
        CalculationResult.objects.filter(method="gauss").update(converged=None)
        page = self.page(1320)
        page.goto(self.live_server_url + reverse("calculate") + f"?dataset={self.table.pk}")
        page.wait_for_selector("#calc-output .js-plotly-plot")
        before = self.geometry(page, "#calc-submit")
        held = []
        url = self.live_server_url + reverse("api_calculate")
        page.route(url, lambda route: held.append(route), times=1)
        with page.expect_request(url):
            page.click("#calc-submit")
        page.wait_for_selector("#calc-output .pending")
        self.assertEqual(before, self.geometry(page, "#calc-submit"))
        self.assertFalse(page.locator(".load-bar").is_visible())
        self.assertEqual(page.locator("#calc-submit").get_attribute("aria-busy"), "true")
        held.pop().continue_()
        page.wait_for_selector("#result-units")
        self.assertEqual(page.locator("#calc-submit").get_attribute("aria-busy"), "false")
        page.goto(self.live_server_url + reverse("result_list"))
        for theme in ("light", "dark"):
            page.evaluate("theme => localStorage.setItem('theme', theme)", theme)
            page.reload()
            page.wait_for_selector(".history-outcome svg")
            self.assertEqual(page.locator(".history-outcome svg:visible").count(), 3)
            for width in (1320, 1024):
                page.set_viewport_size({"width": width, "height": 840})
                self.assertTrue(page.locator(".history-list .table-wrap").evaluate(
                    "el => el.scrollWidth <= el.clientWidth"))

    def test_desktop_account_settings_and_empty_history(self):
        page = self.page(1024)
        page.goto(self.live_server_url + reverse("account_data"))
        self.assert_fits(page)
        page.select_option("#precision", "6")
        page.reload()
        self.assertEqual(page.input_value("#precision"), "6")
        self.assertFalse(page.locator(".account details").evaluate("el => el.open"))
        page.goto(self.live_server_url + reverse("result_list"))
        self.assertFalse(page.locator(".history-tools").is_visible())
        self.assertTrue(page.locator(".history-list .empty a").is_visible())
        page.goto(self.live_server_url + reverse("result_list") + "?q=missing")
        self.assertTrue(page.locator(".history-tools").is_visible())
        for name in ("login", "register"):
            page.context.clear_cookies()
            page.goto(self.live_server_url + reverse(name))
            page.click(".auth button[type=submit]")
            page.wait_for_selector(".auth [aria-invalid=true]")
            self.assertTrue(page.locator(".auth [aria-invalid=true]").evaluate_all(
                "fields => fields.every(el => document.getElementById(el.getAttribute('aria-describedby'))?.innerText)"
            ))

    def test_project_workflow_and_report_options(self):
        ids = [self.client.post(reverse("api_calculate"), {"dataset": self.table.pk, "method": method})
               .json()["result_id"] for method in ("gradient", "gauss")]
        page = self.page(1024, "en")
        page.goto(self.live_server_url + reverse("dataset_detail", args=[self.table.pk]))
        page.click("button[popovertarget=project-picker]")
        page.fill("#project-picker input[name=name]", "Example project")
        page.click("#project-picker form button.btn")
        page.wait_for_selector(".project-sections")
        url = page.url
        for pk in ids:
            page.goto(self.live_server_url + reverse("result_detail", args=[pk]))
            page.click(".report-downloads summary")
            page.select_option("select[name=layout]", "compact")
            page.uncheck("input[value=chart]")
            with page.expect_download() as download:
                page.click("button[value=docx]")
            self.assertTrue(download.value.suggested_filename.endswith(".docx"))
            page.click("button[popovertarget=project-picker]")
            page.click("#project-picker form:first-of-type button.btn")
            page.wait_for_url(url)
        picks = page.locator("[data-pick-run]")
        picks.first.check()
        picks.last.check()
        page.click("#compare-picks .btn--primary")
        page.wait_for_selector("#saved-comparison")
        page.click("button[popovertarget=project-picker]")
        page.click("#project-picker form:first-of-type button.btn")
        page.wait_for_url(url)
        self.assertEqual(page.locator('a[href*="compare/?run="]').count(), 1)
        self.assert_fits(page)

    def test_desktop_layout_axes(self):
        single, multiple = [
            self.client.post(reverse("api_calculate"), {
                "dataset": self.table.pk, "method": method, "save_comparison": "1",
            }).json()["result_id"] for method in ("gradient", "all")
        ]
        page = self.page(1024)

        def box(selector):
            return page.locator(selector).first.bounding_box()

        def center(selector):
            rect = box(selector)
            return rect["y"] + rect["height"] / 2

        for width in (1024, 1320):
            page.set_viewport_size({"width": width, "height": 900})
            page.goto(self.live_server_url + reverse("dataset_create"))
            tabs = box("main .tabs")
            form = box("main .grid")
            page.goto(self.live_server_url + reverse("dataset_create") + "?mode=pressure")
            self.assertEqual(tabs, box("main .tabs"))
            self.assertEqual(form["y"], box("main .grid")["y"])
            self.assertEqual(form["y"], box(".preview-panel")["y"])
            page.goto(self.live_server_url + reverse("quick_fit"))
            sidebar = box(".fit-input")
            self.assertEqual(sidebar["y"], box(".fit-output")["y"])
            page.wait_for_selector("#fit-plot .point")
            self.assertEqual(sidebar["y"], box(".fit-output")["y"])
            for name, selector in [("calculate", "#calc-form"), ("crosscheck", "#cross-form")]:
                page.goto(self.live_server_url + reverse(name))
                self.assertEqual(sidebar["width"], box(selector)["width"])
                self.assertEqual(sidebar["x"], box(selector)["x"])
            page.goto(self.live_server_url + reverse("result_list"))
            page.wait_for_selector("[data-pick-run]")
            dates = page.locator(".history-list td:first-child a").evaluate_all(
                "links => links.map(a => a.getBoundingClientRect().left)")
            self.assertEqual(len(dates), 2)
            self.assertAlmostEqual(*dates, delta=1)
            for pk in [single, multiple]:
                page.goto(self.live_server_url + reverse("result_detail", args=[pk]))
                page.wait_for_selector(".result-actions")
                self.assertAlmostEqual(center(".page-head h1"), center(".report-actions"), delta=1)
                self.assertAlmostEqual(center(".result-content h2"), center(".result-actions"), delta=2)
                self.assert_fits(page)

    def test_desktop_control_alignment(self):
        self.client.post(reverse("api_calculate"), {"dataset": self.table.pk, "method": "gradient"})
        page = self.page(1320)
        def style(selector):
            return page.locator(selector).first.evaluate("""el => {
                const s = getComputedStyle(el);
                return [el.offsetHeight, s.padding, s.font, s.borderRadius, s.color, s.backgroundColor, s.border];
            }""")

        for theme in ("light", "dark"):
            page.goto(self.live_server_url + reverse("reference"))
            page.evaluate("theme => localStorage.setItem('theme', theme)", theme)
            page.reload()
            self.assertEqual(page.locator("html").get_attribute("data-theme"), theme)
            self.assertEqual(self.geometry(page, "#catalog-query")[2],
                             self.geometry(page, ".catalog-search .btn")[2])
            tabs = self.geometry(page, ".catalog-intro .catalog-switch")[2]
            page.mouse.move(0, 0)
            search = style(".catalog-search .btn")
            selected = style(".catalog-switch [aria-current]")
            page.goto(self.live_server_url + reverse("result_list"))
            self.assertEqual(self.geometry(page, ".history-status")[2], tabs)
            self.assertEqual(style(".history-actions button"), search)
            self.assertEqual(style(".history-status [aria-current]"), selected)
            page.goto(self.live_server_url + reverse("quick_fit"))
            page.wait_for_selector("#fit-plot .point")
            self.assertEqual(style(".fit-switch [aria-pressed=true]"), selected)
            self.assertEqual(style(".fit-input .btn--primary"), search)
            self.assertEqual(style("#transfer-fit"), search)
            page.goto(self.live_server_url + reverse("crosscheck"))
            self.assertAlmostEqual(self.geometry(page, "#cross-form")[0],
                                   self.geometry(page, "#cross-empty")[0], delta=1)
            page.goto(self.live_server_url + reverse("calculate") + f"?dataset={self.table.pk}")
            page.wait_for_selector("#calc-output .js-plotly-plot")
            page.set_viewport_size({"width": 1024, "height": 840})
            self.assertTrue(page.locator(".topbar .nav").is_visible())
            self.assert_fits(page)
            page.set_viewport_size({"width": 1320, "height": 840})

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
                    self.assertEqual(method.input_value(), "least_squares")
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
        page.click('.history-status a[href*="status=met"]')
        page.fill("[name=q]", "Ethanol")
        page.fill("[name=temperature]", "278,15")
        page.select_option("[name=order]", "old")
        page.click(".history-tools button[type=submit]")
        page.click('a:has-text("Далее")')
        second = page.url
        self.assertIn("status=met", second)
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
        self.assert_fits(page)
        page.click('.history-status a[href*="status=limit"]')
        self.assertNotIn("page=", page.url)
        self.assertIn("q=Ethanol", page.url)
        self.assertEqual(page.locator(".history-list tbody tr").count(), 0)
        page.click('.history-status a:has-text("Все статусы")')
        self.assertEqual(page.locator(".history-list tbody tr").count(), 20)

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

    def test_reload_finds_saved_result_after_connection_loss(self):
        page = self.page(390)
        previews = []
        def track_preview(request):
            if request.url.endswith("/preview/"):
                previews.append(request.url)

        page.on("request", track_preview)
        page.goto(self.live_server_url + reverse("calculate") + f"?dataset={self.table.pk}")
        page.wait_for_selector("#calc-output .js-plotly-plot", state="attached")
        self.assertEqual(len(previews), 1)
        committed = []

        def lose_response(route):
            committed.append(route.fetch().json()["result_id"])
            route.abort("connectionreset")

        page.route(self.live_server_url + reverse("api_calculate"), lose_response, times=1)
        page.click("#calc-submit")
        page.wait_for_selector("[data-retry]")
        with page.expect_response(self.live_server_url + reverse("api_recover")) as recovery:
            page.reload()
        self.assertEqual(recovery.value.status, 200)
        self.assertEqual(recovery.value.json()["result_id"], committed[0])
        page.wait_for_selector("#recovered-run a")
        self.assertEqual(len(previews), 2)
        # Missing source points must not prevent access to the saved result.
        page.route(previews[0], lambda route: route.abort(), times=1)
        page.reload()
        page.wait_for_selector("#recovered-run a")
        self.assertEqual(len(previews), 3)
        self.assert_fits(page)
        page.click("#recovered-run a")
        self.assertEqual(page.url, self.live_server_url + reverse("result_detail", args=[committed[0]]))
        page.goto(self.live_server_url + reverse("result_list"))
        self.assertEqual(page.locator(".history-list tbody tr").count(), 1)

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
