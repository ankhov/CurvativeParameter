import math
import re

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User

MIN_POINTS = 2
MAX_POINTS = 500


def parse_points(text, *, pressure=False):
    """Строки «x2; G^E». Разделитель — «;», «,», табуляция или пробел; десятичная
    запятая допускается при разделителе «;» или табуляции. Строки-заголовки пропускаются.
    Возвращает список (x2, ge) или бросает ValidationError со списком ошибок по строкам."""
    points, errors = [], []
    seen = set()
    first = True
    for lineno, raw in enumerate(text.removeprefix("\ufeff").splitlines(), start=1):
        line = raw.strip(" ")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if first:
            first = False
            if pressure and re.fullmatch(r"x[2₂](?: *[;,\t] *| +)p(?: *,? *(?:кпа|kpa))?", line, re.I):
                continue
            if not pressure and re.fullmatch(r"x[2₂](?: *[;,\t] *| +)g(?:\^?e|ᴱ)(?: *,? *(?:дж/моль|j/mol))?", line, re.I):
                continue
        if ";" in line or "\t" in line:
            parts = [p.strip().replace(",", ".") for p in line.replace("\t", ";").split(";")]
        elif "," in line:
            parts = [p.strip() for p in line.split(",")]
        else:
            parts = line.split()
        if len(parts) != 2 or not all(parts):
            errors.append(f"Строка {lineno}: нужны ровно два заполненных столбца.")
            continue
        try:
            x, g = (float(p) for p in parts)
        except ValueError:
            errors.append(f"Строка {lineno}: ожидаются два числа, получено «{line[:60]}»")
            continue
        if not (math.isfinite(x) and math.isfinite(g)):
            errors.append(f"Строка {lineno}: значения должны быть конечными числами")
        elif pressure and (not 0 <= x <= 1 or g <= 0):
            errors.append(f"Строка {lineno}: нужен состав от 0 до 1 и положительное давление в кПа.")
        elif not pressure and not 0 < x < 1:
            errors.append(f"Строка {lineno}: x2 = {x} вне интервала (0; 1)")
        elif not pressure and x in seen:
            errors.append(f"Строка {lineno}: значения x2 повторяются.")
        else:
            seen.add(x)
            points.append((x, g))
    if errors:
        raise forms.ValidationError(errors[:10])
    if pressure and not points:
        raise forms.ValidationError("Введите хотя бы одно измерение давления.")
    if not pressure and len(points) < MIN_POINTS:
        raise forms.ValidationError("Нужно минимум две экспериментальные точки.")
    if len(points) > MAX_POINTS:
        raise forms.ValidationError(f"Слишком много точек (максимум {MAX_POINTS}).")
    return sorted(points)


class IsothermForm(forms.Form):
    solution = forms.CharField(label="Система", max_length=200, required=False,
                               help_text="Например: 1-Chlorobutane(1) + Ethanol(2)")
    temperature = forms.FloatField(label="Температура, K", min_value=0.01, max_value=2000, localize=True)
    points = forms.CharField(label="Экспериментальные точки", required=False, widget=forms.Textarea)
    file = forms.FileField(label="или CSV-файл", required=False)

    def clean_file(self):
        f = self.cleaned_data.get("file")
        if f and f.size > 1024 * 1024:
            raise forms.ValidationError("Файл больше 1 МБ.")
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
                self.add_error("file", "Файл должен быть в кодировке UTF-8.")
                return data
        if not text.strip():
            self.add_error("points", "Вставьте точки или загрузите файл.")
            return data
        try:
            data["parsed_points"] = parse_points(text)
        except forms.ValidationError as e:
            self.add_error("file" if f else "points", e)
        return data


class PressureCheckForm(forms.Form):
    p1 = forms.FloatField(label="Давление насыщенного пара компонента 1, кПа", localize=True)
    p2 = forms.FloatField(label="Давление насыщенного пара компонента 2, кПа", localize=True)
    uncertainty = forms.FloatField(label="Неопределённость давления ±, кПа (общая для серии)",
                                   localize=True, required=False, min_value=0)
    points = forms.CharField(label="Независимые измерения x₂ и P, кПа", widget=forms.Textarea(attrs={"rows": 5}),
                             help_text="Вставьте два столбца через табуляцию или точку с запятой. Заголовок x2;P необязателен.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("p1", "p2", "uncertainty"):
            self.fields[name].widget.attrs.update({"class": "input input--mono", "inputmode": "decimal"})
        self.fields["points"].widget.attrs.update({"class": "textarea", "spellcheck": "false"})

    def clean_points(self):
        return parse_points(self.cleaned_data["points"], pressure=True)

    def clean(self):
        data = super().clean()
        for field in ("p1", "p2"):
            if field in data and data[field] <= 0:
                self.add_error(field, "Введите положительное давление.")
        return data


class DatasetForm(IsothermForm):
    title = forms.CharField(label="Название", max_length=200)


class EvaluateForm(forms.Form):
    a12 = forms.FloatField(min_value=-50, max_value=50)
    a21 = forms.FloatField(min_value=-50, max_value=50)


class RegisterForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["username"]


class LoginForm(AuthenticationForm):
    error_messages = {
        "invalid_login": "Неверное имя пользователя или пароль.",
        "inactive": "Аккаунт отключён.",
    }
