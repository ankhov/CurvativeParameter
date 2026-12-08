"""Anonymous first-party events. Signed form tokens contain random IDs only."""
from uuid import uuid4

from django.conf import settings
from django.core import signing

from .models import FitEvent

SALT = "main.quick-fit.analytics"


def event(token, name, *, attribution=None):
    if not settings.FIT_ANALYTICS or not token:
        return
    try:
        journey, scenario, action = signing.loads(token, salt=SALT, max_age=86400)
    except signing.BadSignature:
        return
    FitEvent.objects.get_or_create(journey=journey, action_id=action, event=name,
                                   defaults={"scenario": scenario, **(attribution or {})})


def form_token(request, scenario=None):
    if not settings.FIT_ANALYTICS or request.method == "HEAD":
        return ""
    if scenario is None:
        previous = request.POST.get("fit_action", "")
        if not previous:
            return ""
        try:
            journey, scenario, _ = signing.loads(previous, salt=SALT, max_age=86400)
        except signing.BadSignature:
            return ""
    else:
        key = "fit_journey_" + scenario
        journey = request.session.get(key)
        if not journey:
            journey = request.session[key] = str(uuid4())
        opening = signing.dumps([journey, scenario, journey], salt=SALT)
        fields = ("utm_source", "utm_medium", "utm_campaign")
        values = tuple(request.GET.get(field, "") for field in fields)
        attribution = {}
        if values in settings.FIT_UTM_LINKS and all(len(request.GET.getlist(f)) == 1 for f in fields):
            attribution = dict(zip(fields, values))
        event(opening, "open", attribution=attribution)
        if scenario == "example":
            event(opening, "success")
    return signing.dumps([journey, scenario, str(uuid4())], salt=SALT)
