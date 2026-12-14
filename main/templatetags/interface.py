import json
from pathlib import Path

from django import template
from django.utils import translation

register = template.Library()
EN = json.loads((Path(__file__).resolve().parents[1] / "data/en.json").read_text(encoding="utf-8"))


@register.simple_tag
@register.filter
def ui(value):
    if translation.get_language() != "en":
        return value
    return EN.get(str(value), value)
