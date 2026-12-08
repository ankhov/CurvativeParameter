from statistics import median

from django.core.management.base import BaseCommand
from django.db.models import Count, Min, Q

from main.models import FitEvent


class Command(BaseCommand):
    help = "Сводка быстрого подбора по сценариям за всё время"

    def add_arguments(self, parser):
        parser.add_argument("--by-utm", action="store_true", help="Разбить пути по источнику открытия формы")

    def handle(self, *args, **options):
        for scenario in ("own", "example"):
            events = FitEvent.objects.filter(scenario=scenario)
            if not options["by_utm"]:
                self.summary(scenario, events)
                continue
            fields = ("utm_campaign", "utm_source", "utm_medium")
            opened = events.filter(event="open")
            for group in opened.values(*fields).distinct().order_by(*fields):
                label = " / ".join(group[f] for f in fields) if group["utm_campaign"] else "без меток"
                cohort = opened.filter(**group).values("journey")
                self.summary(f"{scenario} [{label}]", events.filter(journey__in=cohort))

    def summary(self, scenario, events):
        journeys = events.values("journey").annotate(
            opened=Min("created_at", filter=Q(event="open")),
            first_result=Min("created_at", filter=Q(event="success")),
        )
        times = [(j["first_result"] - j["opened"]).total_seconds() for j in journeys
                 if j["opened"] and j["first_result"]]
        counts = dict(events.values_list("event").annotate(total=Count("id")))
        attempts = counts.get("success", 0) + counts.get("failure", 0)
        successful = events.filter(event="success").values("journey").distinct()
        def journeys_with(event):
            return events.filter(event=event, journey__in=successful).values("journey").distinct().count()

        def percent(n, d):
            return f"{100*n/d:.1f}%" if d else "—"
        duration = f"{median(times):.2f} с" if times else "—"
        self.stdout.write(f"{scenario}: {counts}; успешные подборы "
                          f"{percent(counts.get('success', 0), attempts)}, "
                          f"медиана до результата {duration}, "
                          f"начат перенос {percent(journeys_with('transfer'), successful.count())}, "
                          f"сохранено {percent(journeys_with('save'), successful.count())}")
