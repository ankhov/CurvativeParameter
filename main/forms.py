import math
import re

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User

MIN_POINTS = 2
MAX_POINTS = 500


def parse_points(text):
    """Строки «x2; G^E». Разделитель — «;», «,», табуляция или пробел; десятичная
    запятая допускается при разделителе «;» или табуляции. Строки-заголовки пропускаются.
    Возвращает список (x2, ge) или бросает ValidationError со списком ошибок по строкам."""
    points, errors = [], []
    first = True
    for lineno, raw in enumerate(text.removeprefix("\ufeff").splitlines(), start=1):
        line = raw.strip(" ")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if first:
            first = False
            if re.fullmatch(r"x[2₂](?: *[;,\t] *| +)g(?:\^?e|ᴱ)(?: *,? *(?:дж/моль|j/mol))?", line, re.I):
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
            errors.append(f"Строка {lineno}: ожидаются два числа «x2; GE», получено «{line[:60]}»")
            continue
        if not (math.isfinite(x) and math.isfinite(g)):
            errors.append(f"Строка {lineno}: значения должны быть конечными числами")
        elif not 0 < x < 1:
            errors.append(f"Строка {lineno}: x2 = {x} вне интервала (0; 1)")
        else:
            points.append((x, g))
    if errors:
        raise forms.ValidationError(errors[:10])
    if len(points) < MIN_POINTS:
        raise forms.ValidationError("Нужно минимум две экспериментальные точки.")
    if len(points) > MAX_POINTS:
        raise forms.ValidationError(f"Слишком много точек (максимум {MAX_POINTS}).")
    if len({x for x, _ in points}) != len(points):
        raise forms.ValidationError("Значения x2 повторяются.")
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
        if self.files.get("file"):
            self.data = self.data.copy()
            self.data["points"] = ""
        if f:
            try:
                text = f.read().decode("utf-8-sig")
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
