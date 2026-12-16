from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from main.models import FitEvent


class Command(BaseCommand):
    help = "Preview expired fit events. Deletion requires --apply."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, required=True)
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        days = options["days"]
        if days < 1:
            raise CommandError("--days must be a positive integer")
        try:
            cutoff = timezone.now() - timedelta(days=days)
        except OverflowError as exc:
            raise CommandError("Retention interval exceeds the supported date range") from exc
        expired = FitEvent.objects.filter(created_at__lt=cutoff)
        if options["apply"]:
            count, _ = expired.delete()
            action = "deleted"
        else:
            count = expired.count()
            action = "preview"
        self.stdout.write(f"fit_events action={action} count={count} cutoff={cutoff.isoformat()}")
