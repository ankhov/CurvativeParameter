import math
import re
from decimal import Decimal, InvalidOperation

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.utils.translation import get_language

from .templatetags.interface import ui

MIN_POINTS = 2
MAX_POINTS = 500


def parse_points(text, *, pressure=False, basis="x2"):
    """Строки «x1 или x2; G^E или P». Разделитель — «;», «,», табуляция или пробел; десятичная
    запятая допускается при разделителе «;» или табуляции. Строки-заголовки пропускаются.
    Возвращает список (x2, ge) или бросает ValidationError со списком ошибок по строкам."""
    if basis not in ("auto", "x1", "x2"):
        raise forms.ValidationError(ui("Выберите x₁ или x₂ для первого столбца."))
    automatic = basis == "auto"
    if automatic:
        basis = "x2"
    factors = {"pa": .001, "па": .001, "mpa": 1000, "мпа": 1000, "bar": 100, "бар": 100,
               "kj/mol": 1000, "кдж/моль": 1000}
    factor = 1
    points, errors = [], []
    seen = set()
    first = True
    for lineno, raw in enumerate(text.removeprefix("\ufeff").splitlines(), start=1):
        line = raw.strip(" ")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if first:
            first = False
            quantity = r"p(?: *,? *([км]?па|[km]?pa|bar|бар))?" if pressure else r"g(?:\^?e|ᴱ)(?: *,? *(к?дж/моль|k?j/mol))?"
            title = re.sub(r"\(([^()]+)\)$|\[([^\[\]]+)\]$", r" \1\2", line)
            header = re.fullmatch(r"x([12₁₂])(?: *[;,\t] *| +)" + quantity, title, re.I)
            if header:
                detected = "x1" if header[1] in "1₁" else "x2"
                if automatic:
                    basis = detected
                if detected != basis:
                    raise forms.ValidationError(ui("Заголовок не совпадает с выбранной долей. Проверьте x₁ и x₂."))
                unit = header[2] or ""
                factor = 1e-6 if unit.startswith(("m", "м")) else factors.get(unit.lower(), 1)
                continue
        if ";" in line or "\t" in line:
            parts = [p.strip().replace(",", ".") for p in line.replace("\t", ";").split(";")]
        elif "," in line:
            parts = [p.strip() for p in line.split(",")]
        else:
            parts = line.split()
        if len(parts) != 2 or not all(parts):
            errors.append(f"Row {lineno}: fill in exactly two columns." if get_language() == "en" else f"Строка {lineno}: нужны ровно два заполненных столбца.")
            continue
        try:
            x, g = (float(p) for p in parts)
            g *= factor
            if basis == "x1" and 0 <= x <= 1:
                # Subtract before conversion to float so 1 - 0.8 matches a direct 0.2.
                x = float(1 - Decimal(parts[0]))
        except (ValueError, InvalidOperation):
            errors.append(f"Row {lineno}: expected two numbers, got “{line[:60]}”" if get_language() == "en" else f"Строка {lineno}: ожидаются два числа, получено «{line[:60]}»")
            continue
        if not (math.isfinite(x) and math.isfinite(g)):
            errors.append(f"Row {lineno}: values must be finite numbers." if get_language() == "en" else f"Строка {lineno}: значения должны быть конечными числами")
        elif pressure and (not 0 <= x <= 1 or g <= 0):
            errors.append(f"Row {lineno}: composition must be between 0 and 1 and pressure must be positive in kPa." if get_language() == "en" else f"Строка {lineno}: нужен состав от 0 до 1 и положительное давление в кПа.")
        elif not pressure and not 0 < x < 1:
            errors.append(f"Row {lineno}: {basis} = {parts[0]} outside (0, 1)" if get_language() == "en" else f"Строка {lineno}: {basis} = {parts[0]} вне интервала (0; 1)")
        elif not pressure and x in seen:
            errors.append(f"Row {lineno}: duplicate {basis}." if get_language() == "en" else f"Строка {lineno}: значения {basis} повторяются.")
        else:
            seen.add(x)
            points.append((x, g))
    if errors:
        raise forms.ValidationError(errors[:10])
    if pressure and not points:
        raise forms.ValidationError(ui("Введите хотя бы одно измерение давления."))
    if not pressure and len(points) < MIN_POINTS:
        raise forms.ValidationError(ui("Нужно минимум две экспериментальные точки."))
    if len(points) > MAX_POINTS:
        raise forms.ValidationError(f"Too many points (maximum {MAX_POINTS})." if get_language() == "en" else f"Слишком много точек (максимум {MAX_POINTS}).")
    return sorted(points)


def validate_pressure_fit(x):
    if len({v for v in x if 0 < v < 1}) < 2:
        raise forms.ValidationError(ui("Нужны хотя бы два разных состава с 0 < x₂ < 1."))


class DecimalInput(forms.FloatField):
    def to_python(self, value):
        if isinstance(value, str):
            value = value.replace(",", ".")
        return super().to_python(value)


class IsothermForm(forms.Form):
    pressure = False
    solution = forms.CharField(label="Система", max_length=200, required=False,
                               help_text="Например: 1-Chlorobutane(1) + Ethanol(2)")
    temperature = DecimalInput(label="Температура, K", min_value=0.01, max_value=2000, localize=True)
    points = forms.CharField(label="Экспериментальные точки", required=False, widget=forms.Textarea)
    file = forms.FileField(label="или CSV-файл", required=False)

    def clean_file(self):
        f = self.cleaned_data.get("file")
        if f and f.size > 1024 * 1024:
            raise forms.ValidationError(ui("Файл больше 1 МБ."))
        return f

    def clean(self):
        data = super().clean()
        text = data.get("points", "")
        f = data.get("file")
        if f:
            try:
                text = f.read().decode("utf-8-sig")
                self.data = self.data.copy()
                self.data["points"] = text
            except UnicodeDecodeError:
                self.add_error("file", ui("Файл должен быть в кодировке UTF-8."))
                return data
        if not text.strip():
            self.add_error("points", ui("Вставьте точки или загрузите файл."))
            return data
        try:
            data["parsed_points"] = parse_points(text, pressure=self.pressure, basis=self.data.get("basis", "x2"))
            if self.pressure:
                validate_pressure_fit(x for x, _ in data["parsed_points"])
        except forms.ValidationError as e:
            self.add_error("file" if f else "points", e)
        return data


class PressureCheckForm(forms.Form):
    p1 = DecimalInput(label="Давление насыщенного пара компонента 1, кПа", localize=True)
    p2 = DecimalInput(label="Давление насыщенного пара компонента 2, кПа", localize=True)
    uncertainty = DecimalInput(label="Неопределённость давления ±, кПа (общая для серии)",
                                   localize=True, required=False, min_value=0)
    points = forms.CharField(label="Состав и давление P, кПа", widget=forms.Textarea(attrs={"rows": 5}),
                             help_text="Разделите состав и давление табуляцией или точкой с запятой.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("p1", "p2", "uncertainty"):
            self.fields[name].widget.attrs.update({"class": "input input--mono", "inputmode": "decimal"})
        self.fields["points"].widget.attrs.update({"class": "textarea", "spellcheck": "false"})

    def clean_points(self):
        return parse_points(self.cleaned_data["points"], pressure=True, basis=self.data.get("basis", "x2"))

    def clean(self):
        data = super().clean()
        for field in ("p1", "p2"):
            if field in data and data[field] <= 0:
                self.add_error(field, ui("Введите положительное давление."))
        return data


class DatasetForm(IsothermForm):
    title = forms.CharField(label="Название", max_length=200)


class PressureDatasetForm(DatasetForm):
    pressure = True
    p1 = DecimalInput(label="P₁⁰, кПа", localize=True)
    p2 = DecimalInput(label="P₂⁰, кПа", localize=True)

    def clean(self):
        data = super().clean()
        for key in ("p1", "p2"):
            if key in data and data[key] <= 0:
                self.add_error(key, ui("Давление насыщения должно быть положительным."))
        return data


class EvaluateForm(forms.Form):
    a12 = DecimalInput(min_value=-50, max_value=50)
    a21 = DecimalInput(min_value=-50, max_value=50)


class RegisterForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["username"]


class LoginForm(AuthenticationForm):
    error_messages = {
        "invalid_login": "Неверное имя пользователя или пароль.",
        "inactive": "Аккаунт отключён.",
    }
