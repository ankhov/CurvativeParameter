import csv
from pathlib import Path

from django.db import migrations

ALGORITHM_KEYS = {
    "Метод Гаусса": "gauss",
    "Метод Гаусса с переменным шагом": "gauss_step",
    "Метод градиентного спуска": "gradient",
    "Метод градиентного спуска с переменным шагом": "gradient_step",
    "Метод симуляции отжига": "annealing",
}


def forward(apps, schema_editor):
    Table = apps.get_model("main", "Table")
    Point = apps.get_model("main", "Point")
    Result = apps.get_model("main", "CalculationResult")
    Reference = apps.get_model("main", "ReferenceEntry")

    # M2M → FK: точка, попавшая в несколько наборов, копируется в каждый
    for table in Table.objects.all():
        table.title = table.title.strip()
        table.solution = table.solution.strip()
        table.save(update_fields=["title", "solution"])
        for point in table.points.all():
            if point.table_id is None:
                point.table_id = table.id
                point.save(update_fields=["table"])
            elif point.table_id != table.id:
                Point.objects.create(table_id=table.id, x_value=point.x_value, y_value=point.y_value)
    Point.objects.filter(table__isnull=True).delete()

    # Старые строки результатов: граничные нули больше не входят в средние
    for res in Result.objects.all():
        rows = []
        for r in res.table_data or []:
            boundary = r.get("x2") in (0, 0.0, 1, 1.0) and not r.get("gexp")
            rows.append({
                "x2": r.get("x2"), "gexp": r.get("gexp"), "gmod": r.get("gmod"),
                "abs": None if boundary else r.get("delta"),
                "rel": None if boundary else r.get("sigma"),
                "boundary": boundary,
            })
        rel = [r["rel"] for r in rows if r["rel"] is not None]
        absolute = [r["abs"] for r in rows if r["abs"] is not None]
        res.table_data = rows
        res.average_op = sum(rel) / len(rel) if rel else None
        res.metrics = {
            "n": len(absolute),
            "mean_rel": res.average_op,
            "max_rel": max(rel) if rel else None,
            "mean_abs": sum(absolute) / len(absolute) if absolute else None,
            "rmse": None,
        }
        res.method = ALGORITHM_KEYS.get(res.algorithm, "")
        res.title = res.title.strip()
        res.save()

    path = Path(__file__).resolve().parent.parent / "data" / "reference.csv"
    with path.open(encoding="utf-8") as fh:
        Reference.objects.bulk_create([
            Reference(system=row["System"].strip(), temperature=float(row["Temperature"]),
                      a12=float(row["A12"]), a21=float(row["A21"]),
                      abs_error=float(row["OA"]), rel_error=float(row["AA"]))
            for row in csv.DictReader(fh)
        ])


def backward(apps, schema_editor):
    apps.get_model("main", "ReferenceEntry").objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("main", "0021_rework_schema")]
    operations = [migrations.RunPython(forward, backward)]
