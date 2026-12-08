from django import template
from django.conf import settings
from django.urls import reverse

register = template.Library()


@register.simple_tag
def public_url(route):
    return settings.PUBLIC_ORIGIN + reverse(route)
