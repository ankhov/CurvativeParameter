import re

from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


class Table(models.Model):
    """Экспериментальный набор: изотерма Gᴱ или P одной бинарной системы."""
    owner = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE,
                              related_name="tables")  # null — общий набор, правит только staff
    title = models.CharField(max_length=200)
    solution = models.CharField("система", max_length=200, blank=True, default="")
    temperature = models.FloatField()
    p1_sat = models.FloatField(null=True, blank=True)
    p2_sat = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    @property
    def saturation(self):
        return [self.p1_sat, self.p2_sat] if self.p1_sat is not None else None

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(models.Q(p1_sat__isnull=True, p2_sat__isnull=True)
                           | models.Q(p1_sat__isnull=False, p2_sat__isnull=False, p1_sat__gt=0, p2_sat__gt=0)),
                name="table_saturation_pair",
            )
        ]

    def __str__(self):
        return self.title

    @property
    def comparison_label(self):
        title = self.title.strip() or self.solution.strip() or "Изотерма"
        # Imported series often already end with the temperature, sometimes without K.
        suffix = re.search(r"(?<![\w.,])([0-9]+(?:[.,][0-9]+)?)\s*[KК]?\s*\)?$", title, re.I)
        if suffix and float(suffix[1].replace(",", ".")) == self.temperature:
            return title
        return f"{title} · {self.temperature:g} K"

    def xy(self):
        pts = list(self.points.values_list("x_value", "y_value"))
        return [p[0] for p in pts], [p[1] for p in pts]

    def can_edit(self, user):
        return user.is_authenticated and (
            self.owner_id == user.id
            or (self.owner_id is None and user.is_staff and user.has_perm("main.delete_table"))
        )


class Point(models.Model):
    table = models.ForeignKey(Table, on_delete=models.CASCADE, related_name="points")
    x_value = models.FloatField()  # x2, мольная доля второго компонента
    y_value = models.FloatField()  # Gᴱ, Дж/моль или P, кПа

    class Meta:
        ordering = ["x_value", "id"]

    def __str__(self):
        return f"{self.x_value}; {self.y_value}"


class CalculationResult(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    request_id = models.UUIDField(null=True, editable=False)
    request_hash = models.CharField(max_length=64, blank=True, editable=False)
    table = models.ForeignKey(Table, null=True, blank=True, on_delete=models.SET_NULL, related_name="results")
    title = models.TextField()
    solution = models.CharField(max_length=200, blank=True)
    method = models.CharField(max_length=32, blank=True, default="")
    algorithm = models.CharField(max_length=100)
    param_a = models.FloatField()
    param_b = models.FloatField()
    converged = models.BooleanField(null=True)
    iterations = models.IntegerField()
    average_op = models.FloatField(null=True)  # средняя относительная погрешность, %
    exec_time = models.FloatField()
    table_data = models.JSONField()  # строки сравнения (thermo.evaluate)
    metrics = models.JSONField(default=dict)
    history = models.JSONField(default=dict)  # {"it": [...], "f": [...]}
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "request_id"], name="unique_user_calculation_request"),
        ]

    def __str__(self):
        return f"{self.algorithm}: {self.title}"


class Project(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="projects")
    name = models.CharField(max_length=100)
    datasets = models.ManyToManyField(Table, blank=True)
    results = models.ManyToManyField(CalculationResult, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["owner", "name"], name="unique_project_name")]


class ProjectComparison(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="comparisons")
    # Order determines legend labels and colors when the comparison is reopened.
    series_key = models.CharField(max_length=100)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "series_key"], name="unique_project_comparison")]


class ReferenceEntry(models.Model):
    """Общий набор данных НИР: параметры Маргулеса для систем при разных температурах."""
    system = models.CharField(max_length=200)
    temperature = models.FloatField()
    a12 = models.FloatField()
    a21 = models.FloatField()
    abs_error = models.FloatField("δ, Дж/моль")
    rel_error = models.FloatField("Δ, %")

    class Meta:
        ordering = ["system", "temperature"]


class FitEvent(models.Model):
    utm_source = models.CharField(max_length=64, blank=True, default="")
    utm_medium = models.CharField(max_length=64, blank=True, default="")
    utm_campaign = models.CharField(max_length=64, blank=True, default="")
    journey = models.UUIDField()
    action_id = models.UUIDField()
    scenario = models.CharField(max_length=8)
    event = models.CharField(max_length=16)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["journey", "action_id", "event"],
                                               name="unique_fit_action_event")]
