from functools import partial
from unittest.mock import patch

from main import thermo
from django.contrib.auth.models import Permission, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.forms import ValidationError
from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse

from main.forms import parse_points
from main.models import CalculationResult, Point, ReferenceEntry, Table

from .test_thermo import G, T, X

POINTS_TEXT = "\n".join(f"{x}; {g}" for x, g in zip(X, G))


def make_table(owner, title="Хлорбутан + этанол", points=True):
    table = Table.objects.create(owner=owner, title=title, solution="1-Chlorobutane(1) + Ethanol(2)", temperature=T)
    if points:
        Point.objects.bulk_create([Point(table=table, x_value=x, y_value=g) for x, g in zip(X, G)])
    return table


class ParsePointsTests(SimpleTestCase):
    def test_separators_and_decimal_comma(self):
        self.assertEqual(parse_points("0,1;100\n0.2\t200\n0.3, 300\n0.4 400"),
                         [(0.1, 100), (0.2, 200), (0.3, 300), (0.4, 400)])

    def test_header_and_comments_skipped_and_sorted(self):
        self.assertEqual(parse_points("x2;GE\n# комментарий\n0.6;5\n0.2;3"), [(0.2, 3), (0.6, 5)])

    def test_only_one_header_and_no_missing_columns(self):
        self.assertEqual(parse_points("\ufeff# опыт\nx₂;G^E, Дж/моль\n0,2;5\n0,6;7"), [(0.2, 5), (0.6, 7)])
        for bad in ("описание", "x2;GE\nx2;GE", "0.3;;9", "0.3;9;", "\t0.3\t9", "0.3\t9\t"):
            with self.subTest(line=bad), self.assertRaises(ValidationError):
                parse_points(bad + "\n0.2;5\n0.6;7")

    def test_errors_report_line_numbers(self):
        with self.assertRaises(ValidationError) as cm:
            parse_points("0.1;1\n0.2;abc\n1.5;3")
        text = " ".join(cm.exception.messages)
        self.assertIn("Строка 2", text)
        self.assertIn("Строка 3", text)

    def test_rejects_boundaries_duplicates_and_too_few(self):
        for bad in ("0;0\n0.5;1\n0.6;2", "0.5;1\n0.5;2", "0.5;1"):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                parse_points(bad)


class AccessTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user("alice", password="pw-alice-123")
        self.bob = User.objects.create_user("bob", password="pw-bob-123")
        self.table = make_table(self.alice)

    def test_private_pages_require_login(self):
        for name in ("calculate", "dataset_list", "result_list", "dataset_create"):
            with self.subTest(name=name):
                resp = self.client.get(reverse(name))
                self.assertEqual(resp.status_code, 302)
                self.assertIn(reverse("login"), resp["Location"])

    def test_public_pages(self):
        for name in ("home", "reference", "login", "register"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_other_users_dataset_is_hidden(self):
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(reverse("dataset_detail", args=[self.table.pk])).status_code, 404)
        resp = self.client.post(reverse("api_calculate"), {"dataset": self.table.pk, "method": "gauss"})
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(self.client.post(reverse("dataset_delete", args=[self.table.pk])).status_code, 404)
        self.assertTrue(Table.objects.filter(pk=self.table.pk).exists())

    def test_delete_requires_post(self):
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get(reverse("dataset_delete", args=[self.table.pk])).status_code, 405)
        self.client.post(reverse("dataset_delete", args=[self.table.pk]))
        self.assertFalse(Table.objects.filter(pk=self.table.pk).exists())
        self.assertFalse(Point.objects.exists())  # точки удаляются вместе с набором

    def test_shared_dataset_visible_but_readonly(self):
        shared = make_table(None, title="Общий")
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(reverse("dataset_detail", args=[shared.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse("dataset_delete", args=[shared.pk])).status_code, 404)

    def test_shared_delete_requires_staff_and_permission(self):
        shared = make_table(None)
        url = reverse("dataset_delete", args=[shared.pk])
        self.bob.is_staff = True
        self.bob.save()
        self.client.force_login(self.bob)
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertTrue(Table.objects.filter(pk=shared.pk).exists())
        self.bob.user_permissions.add(Permission.objects.get(content_type__app_label="main", codename="delete_table"))
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertFalse(Table.objects.filter(pk=shared.pk).exists())

    def test_export_formats_are_private_and_not_cached(self):
        self.client.force_login(self.alice)
        self.client.post(reverse("api_calculate"), {"dataset": self.table.pk, "method": "gradient_step"})
        url = reverse("result_export", args=[CalculationResult.objects.get(user=self.alice).pk])
        for kind in ("csv", "json", "docx", "zip"):
            response = self.client.get(url, {"format": kind})
            self.assertEqual(response.status_code, 200)
            self.assertIn("private", response["Cache-Control"])
            self.assertIn("no-store", response["Cache-Control"])
        self.client.logout()
        for kind in ("csv", "json", "docx", "zip"):
            self.assertEqual(self.client.get(url, {"format": kind}).status_code, 302)
        for staff, admin in [(False, False), (True, False), (True, True)]:
            self.bob.is_staff, self.bob.is_superuser = staff, admin
            self.bob.save()
            self.client.force_login(self.bob)
            for kind in ("csv", "json", "docx", "zip"):
                with self.subTest(staff=staff, admin=admin, kind=kind):
                    self.assertEqual(self.client.get(url, {"format": kind}).status_code, 404)

    def test_foreign_records_remain_private_for_all_roles(self):
        self.client.force_login(self.alice)
        self.client.post(reverse("api_calculate"), {"dataset": self.table.pk, "method": "gradient_step"})
        result = CalculationResult.objects.get(user=self.alice)
        make_table(self.bob, title="Другой набор")
        for staff, admin in [(False, False), (True, False), (True, True)]:
            self.bob.is_staff, self.bob.is_superuser = staff, admin
            self.bob.save()
            self.client.force_login(self.bob)
            for name in ("home", "calculate", "dataset_list", "result_list"):
                self.assertNotContains(self.client.get(reverse(name)), self.table.title)
            for name, args, data in [
                ("dataset_detail", [self.table.pk], None),
                ("api_evaluate", [self.table.pk], {"a12": 1, "a21": 1}),
                ("api_calculate", [], {"dataset": self.table.pk, "method": "gradient"}),
                ("dataset_delete", [self.table.pk], {}),
                ("result_detail", [result.pk], None),
                ("result_export", [result.pk], None),
                ("result_delete", [result.pk], {}),
            ]:
                with self.subTest(staff=staff, admin=admin, route=name):
                    url = reverse(name, args=args)
                    response = self.client.get(url) if data is None else self.client.post(url, data)
                    self.assertNotContains(response, self.table.title, status_code=404)
            self.assertTrue(Table.objects.filter(pk=self.table.pk).exists())
            self.assertEqual(list(CalculationResult.objects.values_list("pk", flat=True)), [result.pk])

    def test_csrf_and_logout_invalidate_session(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.alice)
        for name, args in [("register", []), ("login", []), ("logout", []), ("dataset_create", []),
                           ("api_evaluate", [self.table.pk]), ("api_calculate", []),
                           ("dataset_delete", [self.table.pk]), ("result_delete", [1])]:
            with self.subTest(route=name):
                self.assertEqual(client.post(reverse(name, args=args)).status_code, 403)
        self.assertTrue(Table.objects.filter(pk=self.table.pk).exists())
        client.get(reverse("calculate"))
        token = client.cookies["csrftoken"].value
        old_session = client.cookies["sessionid"].value
        url = reverse("dataset_delete", args=[self.table.pk])
        self.assertEqual(client.post(url, {"csrfmiddlewaretoken": "invalid"}).status_code, 403)
        self.assertEqual(client.post(reverse("logout"), {"csrfmiddlewaretoken": token}).status_code, 302)
        client.cookies["sessionid"] = old_session
        self.assertRedirects(client.get(reverse("result_list")), "/login/?next=/results/", fetch_redirect_response=False)

    def test_title_is_escaped(self):
        evil = make_table(self.alice, title="x'); alert(1); ('<b>")
        self.client.force_login(self.alice)
        html = self.client.get(reverse("dataset_detail", args=[evil.pk])).content.decode()
        self.assertNotIn("('<b>", html)
        self.assertIn("&#x27;); alert(1); (&#x27;&lt;b&gt;", html)

    def test_register_without_email_verification(self):
        resp = self.client.post(reverse("register"), {"username": "carol", "email": "",
                                                      "password1": "Strong-pass-42", "password2": "Strong-pass-42"})
        self.assertRedirects(resp, reverse("home"))
        self.assertTrue(User.objects.filter(username="carol").exists())


class DatasetCreateTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", password="pw")
        self.client.force_login(self.user)

    def test_create_from_text(self):
        resp = self.client.post(reverse("dataset_create"), {"title": " Набор ", "temperature": "278.15", "points": POINTS_TEXT})
        table = Table.objects.get()
        self.assertRedirects(resp, reverse("dataset_detail", args=[table.pk]))
        self.assertEqual(table.title, "Набор")
        self.assertEqual(table.owner, self.user)
        self.assertEqual(table.points.count(), len(X))

    def test_create_from_csv_file(self):
        f = SimpleUploadedFile("d.csv", ("x2,GE\n" + "\n".join(f"{x},{g}" for x, g in zip(X, G))).encode("utf-8-sig"))
        self.client.post(reverse("dataset_create"), {"title": "CSV", "temperature": "278.15", "file": f})
        self.assertEqual(Table.objects.get().points.count(), len(X))

    def test_invalid_input_keeps_form_and_shows_errors(self):
        resp = self.client.post(reverse("dataset_create"), {"title": "Плохой", "temperature": "-5", "points": "0.1;1\nоops"})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Строка 2")
        self.assertContains(resp, "Плохой")
        self.assertFalse(Table.objects.exists())


class CalculationApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", password="pw")
        self.client.force_login(self.user)
        self.table = make_table(self.user)

    def test_direct_fit_uses_visible_energy_table_without_saving(self):
        page = self.client.post(reverse("quick_fit"), {"dataset": self.table.pk})
        self.assertContains(page, 'id="fit-result"')
        self.assertEqual(page.context["metrics"]["n"], len(X))
        self.assertFalse(CalculationResult.objects.exists())
        private = make_table(User.objects.create_user("other-owner"))
        self.assertEqual(self.client.post(reverse("quick_fit"), {"dataset": private.pk}).status_code, 404)

    def test_calculation_file_overrides_example_for_both_quantities(self):
        for mode, text in [("energy", b"x2;GE\n0.2;320\n0.8;320"),
                           ("pressure", b"x2;P\n0.2;4.4322\n0.8;2.7858")]:
            with self.subTest(mode=mode):
                response = self.client.post(reverse("api_calculate"), {
                    "mode": mode, "temperature": "298", "p1": "5", "p2": "2",
                    "method": "gradient_step", "points": "old example",
                    "file": SimpleUploadedFile("points.csv", text),
                })
                self.assertEqual(response.json()["metrics"]["n"], 2)

    def test_language_cookie_and_user_content(self):
        target = reverse("reference") + "?q=ethanol"
        changed = self.client.post(reverse("set_language"), {"language": "en", "next": target})
        self.assertRedirects(changed, target)
        self.assertContains(self.client.get(reverse("home")), "Margules parameters")
        page = self.client.get(reverse("calculate"))
        self.assertContains(page, 'lang="en"')
        self.assertContains(page, "Compare all methods")
        self.assertContains(page, self.table.title)
        self.assertEqual(page.headers["Content-Language"], "en")
        self.assertContains(self.client.get(reverse("search_index")), "Calculation history")
        error = self.client.post(reverse("api_calculate"), {"mode": "energy", "temperature": "298,15",
                                                           "points": "0.5;1\n0.5;2", "method": "gradient"})
        self.assertIn("Row 2", error.json()["error"])
        self.client.post(reverse("set_language"), {"language": "ru", "next": target})
        self.assertContains(self.client.get(reverse("calculate")), "Сравнить все методы")

    def test_home_walkthrough_matches_public_example(self):
        from main import home_example

        example = self.client.get(reverse("home")).context["example"]
        fit = self.client.get(reverse("quick_fit")).context
        self.assertEqual(example["system"], fit["system"])
        self.assertEqual(example["temperature"], fit["temperature"])
        points = [[row["x2"], row["gexp"]] for row in fit["plot"]["rows"]]
        self.assertEqual(example["points"], points)
        for name in ("a12", "a21", "rt"):
            self.assertAlmostEqual(example[name], fit["plot"][name])
        self.assertAlmostEqual(example["rmse"], fit["metrics"]["rmse"])
        for key, trace in home_example.build(points)["methods"].items():
            self.assertEqual(example["methods"][key][-1], trace[-1])
            self.assertAlmostEqual(trace[-1][1], 32.59, places=2)

    def test_liquid_home_before_and_after_login(self):
        for action in ("Перейти к расчёту", "Начать расчёт"):
            page = self.client.get(reverse("home"))
            self.assertContains(page, 'class="liquid"')
            self.assertContains(page, "js/home.js")
            self.assertContains(page, "css/home.css")
            self.assertContains(page, action)
            self.assertNotContains(page, 'class="desk"')
            self.client.logout()

    def test_manual_energy_without_datasets_and_restore_from_history(self):
        self.table.delete()
        page = self.client.get(reverse("calculate"))
        self.assertContains(page, "Текст, Excel или CSV")
        self.assertContains(page, 'name="mode" value="energy"')
        self.assertContains(page, 'name="points"')
        body = dict(mode="energy", dataset="", method="gradient_step",
                    temperature="298,15", points="x2;GE\n0,2;320\n0,5;500\n0,8;320")
        data = self.client.post(reverse("api_calculate"), body).json()
        self.assertAlmostEqual(data["params"]["a12"], 0.8068, places=4)
        self.assertEqual(data["metrics"]["n"], 3)
        self.assertFalse(Table.objects.exists())
        result = CalculationResult.objects.get()
        self.assertIsNone(result.table_id)
        detail = self.client.get(reverse("result_detail", args=[result.pk]))
        self.assertNotContains(detail, "исходный набор удалён")
        self.assertEqual(detail.context["result_json"]["curve"], data["curve"])
        self.assertEqual(detail.context["result_json"]["dataset"]["temperature"], 298.15)
        url = reverse("dataset_create") + f"?mode=energy&result={result.pk}"
        initial = self.client.get(url).context["form"].initial
        self.assertEqual(initial["points"], "0.2;320.0\n0.5;500.0\n0.8;320.0")
        saved = self.client.post(url, initial)
        table = Table.objects.get()
        self.assertRedirects(saved, f"{reverse('calculate')}?dataset={table.pk}")
        self.assertIsNone(table.saturation)
        self.assertEqual(table.xy(), ([0.2, 0.5, 0.8], [320, 500, 320]))
        self.client.force_login(User.objects.create_user("second-user"))
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_manual_energy_validation_and_comparison(self):
        body = dict(mode="energy", method="all", temperature="278.15", points=POINTS_TEXT)
        for invalid in ({"temperature": "0"}, {"points": "0;1\n0.5;5"}, {"points": "0.2;1\n0.2;3"}):
            response = self.client.post(reverse("api_calculate"), {**body, **invalid})
            self.assertEqual(response.status_code, 400)
            self.assertIn("error", response.json())
        comparison = self.client.post(reverse("api_calculate"), body).json()
        self.assertEqual(len(comparison["runs"]), 5)
        self.assertFalse(CalculationResult.objects.exists())
        self.assertEqual(Table.objects.count(), 1)

    def test_single_calculation_is_saved(self):
        with self.assertNumQueries(5):  # сессия, пользователь, набор, точки, сохранение
            resp = self.client.post(reverse("api_calculate"), {"dataset": self.table.pk, "method": "gradient_step"})
        data = resp.json()
        self.assertEqual(resp.status_code, 200)
        self.assertAlmostEqual(data["params"]["a12"], 2.4865, places=3)
        self.assertAlmostEqual(data["params"]["a21"], 1.5065, places=3)
        self.assertLess(data["metrics"]["mean_rel"], 7)
        self.assertEqual(len(data["rows"]), len(X) + 2)
        res = CalculationResult.objects.get(pk=data["result_id"])
        self.assertEqual((res.table, res.method, res.user), (self.table, "gradient_step", self.user))

        detail = self.client.get(reverse("result_detail", args=[res.pk]))
        self.assertEqual(detail.status_code, 200)
        export = self.client.get(reverse("result_export", args=[res.pk]))
        self.assertEqual(export["Content-Type"], "text/csv; charset=utf-8")
        self.assertEqual(export.content.decode("utf-8-sig").count("\n"), len(X) + 4)

    def test_stopping_status_round_trip(self):
        for budget, expected, label, code in (
            (1, False, "Достигнут лимит итераций", "false"),
            (200_000, True, "Критерий остановки выполнен", "true"),
        ):
            with self.subTest(budget=budget), patch("main.views.thermo.optimize",
                    partial(thermo.optimize, max_iter=budget)):
                data = self.client.post(reverse("api_calculate"),
                                        {"dataset": self.table.pk, "method": "gauss"}).json()
                self.assertIs(data["converged"], expected)
                pk = data["result_id"]
                self.assertContains(self.client.get(reverse("result_list")), label)
                detail = self.client.get(reverse("result_detail", args=[pk]))
                self.assertIs(detail.context["result_json"]["converged"], expected)
                export = self.client.get(reverse("result_export", args=[pk]))
                self.assertIn("converged=" + code, export.content.decode("utf-8-sig").splitlines()[0])
        CalculationResult.objects.filter(pk=pk).update(converged=None)
        self.assertContains(self.client.get(reverse("result_list")), "Статус не сохранён")
        detail = self.client.get(reverse("result_detail", args=[pk]))
        self.assertIsNone(detail.context["result_json"]["converged"])
        self.assertContains(self.client.get(reverse("result_export", args=[pk])), "converged=unknown")

    def test_comparison_snapshot_and_replay(self):
        response = self.client.post(reverse("api_calculate"),
                                    {"dataset": self.table.pk, "method": "all", "save_comparison": "1"}).json()
        result = CalculationResult.objects.get()
        self.assertEqual(result.pk, response["result_id"])
        self.table.delete()
        detail = self.client.get(reverse("result_detail", args=[result.pk]))
        self.assertEqual(detail.context["result_json"]["runs"], response["runs"])
        replay = self.client.get(reverse("calculate"), {"repeat": result.pk}).context["replay"]
        self.assertEqual(replay["method"], "all")
        self.assertEqual(len(replay["points"].splitlines()), len(response["dataset"]["x"]))
        export = reverse("result_export", args=[result.pk])
        self.assertEqual(self.client.get(export, {"format": "json"}).json()["runs"], response["runs"])
        self.assertContains(self.client.get(export), "annealing")
        metrics = response["runs"][-1]["metrics"]
        self.assertEqual(metrics["stop_reason"], "cooling_complete")
        seed = str(metrics["seed"])
        self.assertContains(self.client.get(export), f"cooling_complete,{seed},PCG64")
        from io import BytesIO
        from xml.etree import ElementTree
        from zipfile import ZipFile
        with ZipFile(BytesIO(self.client.get(export, {"format": "zip"}).content)) as archive:
            self.assertIn("results.json", archive.namelist())
            self.assertIn("parameters.tex", archive.namelist())
            self.assertIn("seed=" + seed, archive.read("parameters.tex").decode())
            compile(archive.read("replot.py"), "replot.py", "exec")
            with ZipFile(BytesIO(archive.read("report.docx"))) as report:
                for name in report.namelist():
                    if not name.endswith(".png"):
                        ElementTree.fromstring(report.read(name))
                self.assertIn("Модель и эксперимент", report.read("word/document.xml").decode())
                self.assertIn("seed=" + seed, report.read("word/document.xml").decode())
                self.assertTrue(report.read("word/media/fit.png").startswith(b"\x89PNG"))
        with ZipFile(BytesIO(self.client.get(export, {"format": "docx", "lang": "en"}).content)) as report:
            document = report.read("word/document.xml").decode()
            self.assertIn("Model and experiment", document)
            self.assertIn("Simulated annealing", document)
            self.assertEqual(document.count("<w:tbl>"), 2)
        history = self.client.get(reverse("result_list"), {"kind": "energy", "method": "all", "q": "хлорбутан"})
        self.assertContains(history, result.title)
        self.assertNotContains(self.client.get(reverse("result_list"), {"kind": "pressure"}), result.title)

    def test_dataset_preview_copy_and_isolation(self):
        preview = reverse("dataset_preview", args=[self.table.pk])
        self.assertEqual(self.client.get(preview).json()["x"], self.table.xy()[0])
        copy = reverse("dataset_create") + f"?copy={self.table.pk}"
        self.assertContains(self.client.get(copy), "Копия")
        self.client.force_login(User.objects.create_user("another_viewer"))
        for url in (preview, copy):
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_compare_runs_all_methods_without_saving(self):
        data = self.client.post(reverse("api_calculate"), {"dataset": self.table.pk, "method": "all"}).json()
        self.assertEqual([r["method"] for r in data["runs"]],
                         ["gauss", "gauss_step", "gradient", "gradient_step", "annealing"])
        self.assertFalse(CalculationResult.objects.exists())

    def test_bad_requests_return_json_errors(self):
        cases = [({"dataset": "", "method": "gauss"}, 400), ({"dataset": self.table.pk, "method": "x"}, 400),
                 ({"dataset": 999, "method": "gauss"}, 404)]
        for body, status in cases:
            with self.subTest(body=body):
                resp = self.client.post(reverse("api_calculate"), body)
                self.assertEqual(resp.status_code, status)
                self.assertIn("error", resp.json())
        empty = make_table(self.user, points=False)
        self.assertEqual(self.client.post(reverse("api_calculate"), {"dataset": empty.pk, "method": "gauss"}).status_code, 400)

    def test_evaluate_manual_parameters(self):
        url = reverse("api_evaluate", args=[self.table.pk])
        data = self.client.post(url, {"a12": "2.4865", "a21": "1.5065"}).json()
        self.assertLess(data["metrics"]["mean_rel"], 7)
        self.assertEqual(len(data["curve"]["x"]), 201)
        self.assertEqual(self.client.post(url, {"a12": "abc", "a21": "1"}).status_code, 400)

    def test_other_user_cannot_see_result(self):
        data = self.client.post(reverse("api_calculate"), {"dataset": self.table.pk, "method": "gauss"}).json()
        other = User.objects.create_user("bob", password="pw")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("result_detail", args=[data["result_id"]])).status_code, 404)
        self.assertEqual(self.client.post(reverse("result_delete", args=[data["result_id"]])).status_code, 404)


class ReferenceTests(TestCase):
    def test_catalog_links_when_last_query_parameter_is_removed(self):
        url = reverse("reference")
        for params, label in [({"section": "pressure"}, "Энергия смесей"),
                              ({"q": "этанол"}, "Сбросить поиск"),
                              ({"system": ReferenceEntry.objects.first().system}, "К результатам поиска")]:
            with self.subTest(label=label):
                tab = ' class="tab"' if "section" in params else ""
                self.assertContains(self.client.get(url, params), f'<a{tab} href="{url}">{label}</a>', html=True)

    def test_catalog_search_and_pagination(self):
        url = reverse("reference")
        first = self.client.get(url)
        self.assertTrue(first.context["page"].has_next())
        self.assertNotContains(first, "plotly-basic")
        second = self.client.get(url, {"page": 2})
        self.assertNotEqual(first.context["page"][0], second.context["page"][0])
        for query in ("этанол + хлорбутан", "CHLOROBUTANE ethanol"):
            matches = self.client.get(url, {"q": query}).context["page"]
            self.assertEqual(matches.paginator.count, 2)
        self.assertContains(self.client.get(url, {"q": "неизвестное"}), "Совпадений нет")
        for query in ("1-хлорбутан", "chlorobutane"):
            page = self.client.get(url, {"q": query, "section": "pressure"}).context["page"]
            self.assertEqual(page[0]["key"], "chlorobutane")

    def test_pressure_catalog_selects_one_substance(self):
        url = reverse("reference")
        for substance, expected in [("chlorobutane", 4.981), ("ethanol", 2.237), ("hexanol", 0.016)]:
            with self.subTest(substance=substance):
                response = self.client.get(url, {"section": "pressure", "substance": substance})
                self.assertEqual(response.context["rows"][0], (278.15, expected))
                self.assertContains(response, "Давление насыщения")
                graph = self.client.get(url, {"section": "pressure", "substance": substance, "view": "graph"})
                self.assertContains(graph, 'id="saturation-chart"')
                self.assertContains(graph, '<polyline points="64,')
                curve = graph.content.decode().split('class="pressure-curve"', 1)[1].split("</svg>", 1)[0]
                self.assertEqual(curve.count("<circle "), len(response.context["rows"]))
                self.assertNotContains(response, 'id="trend-chart"')
        self.assertEqual(self.client.get(url, {"section": "pressure", "substance": "missing"}).status_code, 404)

    def test_pressure_methods_history_and_export(self):
        self.client.force_login(User.objects.create_user("pressure-history"))
        xs = [0.1, 0.25, 0.45, 0.6, 0.75, 0.9]
        values = thermo.mixture_pressure(1.4, 0.7, xs, 5, 2)
        body = dict(mode="pressure", temperature="300", p1="5", p2="2",
                    points="\n".join(f"{x};{p}" for x, p in zip(xs, values)))
        url = reverse("api_calculate")
        comparison = self.client.post(url, dict(body, method="all")).json()
        self.assertEqual(len(comparison["runs"]), 5)
        self.assertFalse(CalculationResult.objects.exists())
        for run in comparison["runs"]:
            self.assertEqual(run["curve"]["y"][0], 5)
            self.assertEqual(run["curve"]["y"][-1], 2)
            self.assertEqual(len(run["rows"]), len(xs))
            if run["method"].startswith("gradient"):
                self.assertTrue(run["converged"])
                self.assertAlmostEqual(run["params"]["a12"], 1.4, places=5)
                self.assertAlmostEqual(run["params"]["a21"], 0.7, places=5)
        data = self.client.post(url, dict(body, method="gradient_step")).json()
        pk = data["result_id"]
        detail = self.client.get(reverse("result_detail", args=[pk]))
        self.assertNotContains(detail, "исходный набор удалён")
        self.assertEqual(detail.context["result_json"]["curve"], data["curve"])
        export = self.client.get(reverse("result_export", args=[pk]))
        self.assertContains(export, "P_exp_kPa")
        self.assertNotContains(export, "GE_exp")
        invalid = dict(body, method="gradient", points="0;5\n1;2")
        self.assertEqual(self.client.post(url, invalid).status_code, 400)
        self.assertEqual(CalculationResult.objects.count(), 1)

    def test_pressure_fit_and_fixed_parameters(self):
        self.client.force_login(User.objects.create_user("pressure-fit"))
        page = self.client.get(reverse("calculate"), {"mode": "pressure"})
        self.assertContains(page, 'name="points"')
        self.assertContains(page, 'name="mode" value="pressure"')
        url = reverse("api_crosscheck")
        base = dict(temperature="278,15", p1="4.981", p2="2.237")
        points = "x2;P\n0.2;4.4322\n0.8;2.7858"
        fit = self.client.post(url, {**base, "mode": "pressure", "points": points}).json()
        self.assertLess(fit["rmse"], 1e-5)
        invalid = dict(base, mode="pressure", points="0;5\n0.5;3\n1;2")
        self.assertEqual(self.client.post(url, invalid).status_code, 400)
        params = dict(base, mode="parameters", a12="-0,123456789", a21="2")
        page = self.client.get(reverse("crosscheck"), params)
        self.assertContains(page, 'value="-0,123456789"')
        self.assertNotContains(page, 'name="points"')
        result = self.client.post(url, params).json()
        self.assertEqual(result["params"], [-0.123456789, 2])
        self.assertAlmostEqual(result["pressure"][100], thermo.mixture_pressure(-0.123456789, 2, 0.5, 4.981, 2.237))
        self.assertNotIn("rmse", result)
        self.assertEqual(self.client.post(url, dict(params, a12="nan")).status_code, 400)

    def test_crosscheck_both_directions(self):
        self.client.force_login(User.objects.create_user("crosscheck"))
        url = reverse("api_crosscheck")
        base = dict(temperature="278,15", p1="4.981", p2="2.237")
        for mode, points in [("energy", "0.2;0\n0.8;0"), ("pressure", "0.2;4.4322\n0.8;2.7858")]:
            with self.subTest(mode=mode):
                data = self.client.post(url, {**base, "mode": mode, "points": points}).json()
                self.assertAlmostEqual(data["pressure"][0], 4.981)
                self.assertAlmostEqual(data["pressure"][-1], 2.237)
                self.assertLess(max(map(abs, data["energy"])), 0.01)
        self.assertEqual(self.client.post(url, {**base, "mode": "pressure", "points": "0.2;-1\n0.8;2"}).status_code, 400)

    def test_reference_loaded_from_csv_by_migration(self):
        self.assertEqual(ReferenceEntry.objects.count(), 128)
        e = ReferenceEntry.objects.get(system="1,4-Dimethylpiperazine(1) + cyclohexane(2)", temperature=273.15)
        self.assertEqual((e.a12, e.a21, e.abs_error, e.rel_error), (0.433, 0.331, 8, 6.7))

    def test_reference_page_and_export(self):
        resp = self.client.get(reverse("reference"), {"system": "1-Chlorobutane(1) + Ethanol(2)", "view": "graph"})
        curves = resp.context["isotherms"]
        self.assertEqual(len(curves), 10)
        self.assertContains(resp, 'id="compare-temperature"')
        for curve, entry in zip(curves, resp.context["entries"]):
            self.assertEqual((curve["temperature"], curve["a12"], curve["a21"]),
                             (entry.temperature, entry.a12, entry.a21))
        self.assertEqual(curves[0]["rows"][0], {"x2": 0.0697, "gexp": 407})
        self.assertEqual(curves[0]["curve"]["y"][0], 0)
        self.assertEqual(curves[0]["curve"]["y"][-1], 0)
        self.assertGreater(max(curves[0]["curve"]["y"]), 1000)
        single = self.client.get(reverse("reference"), {"system": "2-Methyl-1-propanol(1) + n-Hexane(2)", "view": "graph"})
        self.assertEqual(len(single.context["isotherms"]), 1)
        self.assertNotContains(single, 'id="compare-temperature"')
        self.assertEqual(single.context["isotherms"][0]["rows"], [])
        self.assertEqual(self.client.get(reverse("reference"), {"system": "нет такой"}).status_code, 404)
        csv_text = self.client.get(reverse("reference_export")).content.decode("utf-8-sig")
        self.assertEqual(csv_text.strip().count("\n"), 128)

class IsothermComparisonTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("researcher")
        self.client.force_login(self.owner)
        self.first = make_table(self.owner, points=False)
        self.second = Table.objects.create(owner=self.owner, title="Серия 2", solution=self.first.solution,
                                           temperature=T + 5)
        for table, xs in [(self.first, [0.1, 0.3, 0.7]), (self.second, [0.2, 0.4, 0.8])]:
            for x in xs:
                Point.objects.create(table=table, x_value=x, y_value=thermo.ge_model(1, 2, x, table.temperature))
        self.url = reverse("compare_isotherms", args=[self.first.pk])

    def test_dataset_detail_shows_each_analysis_link_once(self):
        page = self.client.get(reverse("dataset_detail", args=[self.first.pk]))
        for url in (reverse("compare_isotherms", args=[self.first.pk]),
                    f"{reverse('crosscheck')}?dataset={self.first.pk}"):
            self.assertContains(page, f'href="{url}"', count=1)

    def test_option_label_preserves_title_without_repeating_temperature(self):
        self.first.temperature = 300.0
        self.first.save()
        self.second.temperature = 278.15
        for title in ("1-Chlorobutane (1) + Ethanol (2) 278.15", "Серия · 278,15 K"):
            self.second.title = title
            self.second.save()
            self.assertContains(self.client.get(self.url), f">{title}</option>")
        self.second.title = "Контрольная серия"
        self.assertEqual(self.second.comparison_label, "Контрольная серия · 278.15 K")

    def test_fit_and_overlap_require_order_confirmation(self):
        query = {"second": self.second.pk}
        self.assertNotContains(self.client.get(self.url, query), "compare-data")
        result = self.client.get(self.url, {**query, "ordered": "yes"})
        self.assertContains(result, "compare-data")
        self.assertEqual((result.context["lower"], result.context["upper"]), (0.2, 0.7))
        self.assertEqual(len(result.context["enthalpy_rows"]), 5)
        for _, h in result.context["enthalpy_rows"]:
            self.assertAlmostEqual(h, 0)
        for series in result.context["series"]:
            self.assertAlmostEqual(series["a12"], 1)
            self.assertAlmostEqual(series["a21"], 2)
        self.second.points.filter(x_value__lt=0.8).delete()
        Point.objects.create(table=self.second, x_value=0.9, y_value=50)
        self.assertContains(self.client.get(self.url, {**query, "ordered": "yes"}), "не пересекаются")

    def test_rejects_hidden_or_same_temperature_dataset(self):
        self.second.temperature = T
        self.second.save()
        query = {"second": self.second.pk, "ordered": "yes"}
        self.assertEqual(self.client.get(self.url, query).status_code, 404)
        self.second.temperature = T + 5
        self.second.owner = User.objects.create_user("other")
        self.second.save()
        self.assertEqual(self.client.get(self.url, query).status_code, 404)
