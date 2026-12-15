from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .models import Table


def project_name(request):
    name = request.POST.get("name", "").strip()
    return name if 0 < len(name) <= 100 else None


@transaction.atomic
def pin(request, *items):
    """Only called with objects already checked by their detail/comparison view."""
    key = request.POST.get("project")
    if key:
        if not key.isascii() or not key.isdecimal() or len(key) > 18:
            raise Http404
        project = get_object_or_404(request.user.projects, pk=key)
    else:
        name = project_name(request)
        if not name:
            messages.error(request, "Укажите название проекта.")
            return redirect(request.get_full_path())
        project, _ = request.user.projects.get_or_create(name=name)
    tables = isinstance(items[0], Table)
    relation = project.datasets if tables else project.results
    relation.add(*items)
    if len(items) > 1:
        prefix = "d" if tables else "r"
        project.comparisons.get_or_create(series_key=prefix + ",".join(str(item.pk) for item in items))
    return redirect("project_detail", project.pk)


@login_required
@require_http_methods(["GET", "POST"])
def projects(request):
    if request.method == "POST":
        name = project_name(request)
        if name:
            project, _ = request.user.projects.get_or_create(name=name)
            return redirect("project_detail", project.pk)
        messages.error(request, "Укажите название проекта.")
        return redirect("projects")
    # Count each relation separately to avoid a datasets × results × comparisons join.
    entries = list(request.user.projects.all())
    for relation in ("datasets", "results", "comparisons"):
        counts = dict(request.user.projects.values_list("pk").annotate(total=Count(relation)).order_by())
        for entry in entries:
            setattr(entry, relation + "_count", counts.get(entry.pk, 0))
    return render(request, "projects/list.html", {"projects": entries})


@login_required
@require_http_methods(["GET", "POST"])
def project_detail(request, pk):
    project = get_object_or_404(request.user.projects, pk=pk)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "delete":
            project.delete()
            return redirect("projects")
        if action == "rename":
            name = project_name(request)
            if not name:
                messages.error(request, "Укажите название проекта.")
            else:
                project.name = name
                try:
                    with transaction.atomic():
                        project.save(update_fields=["name"])
                except IntegrityError:
                    messages.error(request, "Проект с таким названием уже существует.")
        elif action in ("datasets", "results", "comparisons"):
            key = request.POST.get("item", "")
            if not key.isascii() or not key.isdecimal() or len(key) > 18:
                raise Http404
            if action == "comparisons":
                project.comparisons.filter(pk=key).delete()
            else:
                prefix = "d" if action == "datasets" else "r"
                with transaction.atomic():
                    getattr(project, action).remove(int(key))
                    affected = [c.pk for c in project.comparisons.filter(series_key__startswith=prefix)
                                if str(int(key)) in c.series_key[1:].split(",")]
                    project.comparisons.filter(pk__in=affected).delete()
        else:
            return HttpResponseBadRequest()
        return redirect("project_detail", pk)

    datasets = {d.pk: d for d in project.datasets.filter(Q(owner=request.user) | Q(owner=None))}
    results = {r.pk: r for r in project.results.filter(user=request.user).defer("history", "table_data")}
    for result in results.values():
        result.can_compare = bool(result.table_id or result.metrics.get("energy") or result.metrics.get("pressure"))
    comparisons = []
    for comparison in project.comparisons.order_by("-pk"):
        tables = comparison.series_key.startswith("d")
        ids = [int(key) for key in comparison.series_key[1:].split(",")]
        source = datasets if tables else results
        if all(key in source for key in ids):
            if tables:
                comparison.url = reverse("compare_isotherms", args=[ids[0]]) + f"?second={ids[1]}&ordered=yes"
                comparison.labels = [datasets[i].comparison_label for i in ids]
            else:
                comparison.url = reverse("compare_results") + "?" + urlencode({"run": ids}, doseq=True)
                comparison.labels = [f"№{i} · {results[i].title}" for i in ids]
        comparisons.append(comparison)
    return render(request, "projects/detail.html", {
        "project": project, "datasets": datasets.values(), "results": results.values(),
        "comparisons": comparisons,
    })
