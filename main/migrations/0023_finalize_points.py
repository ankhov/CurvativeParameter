import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("main", "0022_migrate_data")]

    operations = [
        migrations.RemoveField(model_name="table", name="points"),
        migrations.AlterField(
            model_name="point", name="table",
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                    related_name="points", to="main.table"),
        ),
        migrations.AlterModelOptions(name="point", options={"ordering": ["x_value", "id"]}),
        migrations.AlterModelOptions(name="table", options={"ordering": ["-created_at", "-id"]}),
        migrations.AlterModelOptions(name="calculationresult", options={"ordering": ["-created_at", "-id"]}),
        migrations.AlterField(model_name="table", name="title", field=models.CharField(max_length=200)),
        migrations.AlterField(
            model_name="table", name="solution",
            field=models.CharField(blank=True, default="", max_length=200, verbose_name="система"),
        ),
    ]
