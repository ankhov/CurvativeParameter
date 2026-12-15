from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from main.forms import parse_points, PressureCheckForm
from main.models import CalculationResult, Table


class CompositionTests(TestCase):
    energy = "x₁;GE\n0,8;300\n0,6;500\n0,1;150"
    canonical = [(0.2, 300), (0.4, 500), (0.9, 150)]

    def setUp(self):
        self.client.force_login(User.objects.create_user("composition"))

    def test_header_and_invalid_input(self):
        self.assertEqual(parse_points(self.energy, basis="x1"), self.canonical)
        for text, basis in [(self.energy, "x2"), ("x2;GE\n0.3;2\n0.7;5", "x1"),
                            ("0.3;2\n0.7;5", "invalid"), ("0;1\n0.2;3", "x1")]:
            with self.assertRaises(ValidationError):
                parse_points(text, basis=basis)

    def test_automatic_units_and_basis(self):
        for header in ("x₁;GE кДж/моль", "x1\tG^E kJ/mol", "X1,Gᴱ, kJ/mol"):
            text = header + "\n0,8;0,3\n0,6;0,5\n0,1;0,15"
            self.assertEqual(parse_points(text, basis="auto"), self.canonical)
        self.assertEqual(parse_points("0.2,300\n0.4,500\n0.9,150", basis="auto"), self.canonical)
        for unit, value in [("Па", 5000), ("MPa", .005), ("bar", .05), ("kPa", 5),
                            ("[mPa]", 5000000), ("(МПа)", .005)]:
            text = f"x1;P {unit}\n1;{value}"
            self.assertEqual(parse_points(text, pressure=True, basis="auto"), [(0, 5)])
        with self.assertRaises(ValidationError):
            parse_points("x1;P psi\n0.3;2", pressure=True, basis="auto")

    def test_uploaded_units_normalized_once(self):
        text = "x1;GE kJ/mol\n0.8;0.3\n0.6;0.5\n0.1;0.15"
        response = self.client.post(reverse("quick_fit"), {
            "basis": "auto", "temperature": "300", "file": SimpleUploadedFile("test.csv", text.encode())})
        saved = response.context["points_text"]
        self.assertEqual(parse_points(saved), self.canonical)
        self.assertAlmostEqual(response.context["plot"]["rt"], 2494.3387854)

    def test_csv_saved_and_reused_once(self):
        response = self.client.post(reverse("dataset_create"), {
            "title": "test", "temperature": "300", "basis": "x1",
            "file": SimpleUploadedFile("series.csv", self.energy.encode())})
        self.assertEqual(response.status_code, 302)
        table = Table.objects.get()
        self.assertEqual(list(table.points.values_list("x_value", "y_value")), self.canonical)
        data = self.client.post(reverse("api_calculate"), {
            "dataset": table.pk, "method": "gauss", "basis": "x1"}).json()
        self.assertEqual(data["dataset"]["x"], [0.2, 0.4, 0.9])

    def test_same_parameters_and_quick_fit(self):
        payload = dict(temperature="300", method="gauss", mode="energy", basis="x1", points=self.energy)
        response = self.client.post(reverse("quick_fit"), payload)
        self.assertEqual(response.context["points_text"].splitlines()[0], "0.2; 300.0")
        a = self.client.post(reverse("api_calculate"), payload).json()
        payload.update(basis="x2", points="0.2;300\n0.4;500\n0.9;150")
        b = self.client.post(reverse("api_calculate"), payload).json()
        self.assertEqual(a["params"], b["params"])
        self.assertEqual(a["rows"], b["rows"])

    def test_pressure_keeps_component_order(self):
        payload = dict(mode="pressure", method="gauss", temperature=300, p1=5, p2=2,
                       basis="x1", points="x1;P\n1;5\n0.8;4.5\n0.3;3.1\n0;2")
        form = PressureCheckForm(payload)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["points"], [(0, 5), (.2, 4.5), (.7, 3.1), (1, 2)])
        response = self.client.post(reverse("api_calculate"), payload).json()
        self.assertEqual(response["dataset"]["x"], [0, .2, .7, 1])
        self.assertEqual(CalculationResult.objects.get().metrics["pressure"]["saturation"], [5, 2])
