import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("main", "0020_delete_dataentry_alter_calculationresult_options_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.DeleteModel(name="Profile"),
        migrations.AddField(
            model_name="table", name="owner",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE,
                                    related_name="tables", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="table", name="created_at",
            field=models.DateTimeField(default=django.utils.timezone.now),
        ),
        migrations.AddField(
            model_name="point", name="table",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE,
                                    related_name="+", to="main.table"),
        ),
        migrations.AddField(
            model_name="calculationresult", name="table",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                    related_name="results", to="main.table"),
        ),
        migrations.AddField(
            model_name="calculationresult", name="method",
            field=models.CharField(blank=True, default="", max_length=32),
        ),
        migrations.AddField(model_name="calculationresult", name="metrics", field=models.JSONField(default=dict)),
        migrations.AddField(model_name="calculationresult", name="history", field=models.JSONField(default=dict)),
        migrations.AlterField(model_name="calculationresult", name="average_op", field=models.FloatField(null=True)),
        migrations.CreateModel(
            name="ReferenceEntry",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("system", models.CharField(max_length=200)),
                ("temperature", models.FloatField()),
                ("a12", models.FloatField()),
                ("a21", models.FloatField()),
                ("abs_error", models.FloatField(verbose_name="δ, Дж/моль")),
                ("rel_error", models.FloatField(verbose_name="Δ, %")),
            ],
            options={"ordering": ["system", "temperature"]},
        ),
    ]
