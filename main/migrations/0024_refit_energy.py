import csv
from pathlib import Path

from django.db import migrations


def apply_fits(apps, schema_editor, reverse=False):
    entries = apps.get_model("main", "ReferenceEntry").objects.using(schema_editor.connection.alias)
    with (Path(__file__).resolve().parents[1] / "data" / "energy_refit_0024.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            fields = ("system", "a12", "a21", "abs_error", "rel_error")
            old = {key: row["old_" + key] for key in fields}
            new = {key: row[key] for key in fields}
            before, after = (new, old) if reverse else (old, new)
            entry = entries.get(temperature=row["temperature"], **before)
            entries.filter(pk=entry.pk).update(**after)


def undo_fits(apps, schema_editor):
    apply_fits(apps, schema_editor, reverse=True)


class Migration(migrations.Migration):
    dependencies = [("main", "0023_finalize_points")]
    operations = [migrations.RunPython(apply_fits, undo_fits)]
