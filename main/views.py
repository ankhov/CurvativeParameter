import csv
import hashlib
import io
import json
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode
from uuid import UUID

from django.core import signing
from django.conf import settings
from django.contrib import messages
from django import forms
import numpy as np
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, FloatField, Max, Min, Q
from django.db.models.functions import Cast, Coalesce
from django.http import Http404, HttpResponse, JsonResponse, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_http_methods

from . import fit_analytics, home_example, solver, thermo
from .errors import error_response
from .forms import (
    MAX_POINTS, MIN_POINTS, DatasetForm, DecimalInput, EvaluateForm, IsothermForm, PressureCheckForm,
    PressureDatasetForm, RegisterForm, parse_points, validate_pressure_fit,
)
from .models import CalculationResult, Point, ReferenceEntry, Table
from .report import export_report
from .projects import pin
from .templatetags.interface import ui
from .security import api_login_required, limited_calculation

METHOD_CHOICES = [(key, label) for key, (label, _) in thermo.METHODS.items()]


# ---------- общие помощники ----------

def visible_tables(user):
    return Table.objects.filter(Q(owner=user) | Q(owner__isnull=True))


def get_visible_table(user, pk):
    return get_object_or_404(visible_tables(user), pk=pk)


def run_method(dataset, method, x, g):
    t = dataset["temperature"]
    saturation = dataset.get("saturation")
    opt = solver.solve(method, x, g, t, saturation)
    rows, metrics = thermo.evaluate(opt.a12, opt.a21, x, g, t, saturation=saturation)
    metrics["stop_reason"] = opt.stop_reason
    if opt.seed is not None:
        metrics.update(seed=opt.seed, rng="PCG64", numpy_version=np.__version__)
    if saturation:
        metrics["pressure"] = {"temperature": t, "saturation": saturation}
    else:
        metrics["energy"] = {"temperature": t}
    return {
        "method": method,
        "method_label": thermo.METHODS[method][0],
        "params": {"a12": opt.a12, "a21": opt.a21},
        "metrics": metrics,
        "iterations": opt.iterations,
        "exec_time": opt.exec_time,
        "converged": opt.converged,
        "history": opt.history,
        "rows": rows,
        "curve": thermo.model_curve(opt.a12, opt.a21, t, saturation=saturation),
    }


def dataset_payload(table, x=None, g=None):
    if x is None:
        x, g = table.xy()
    return {"id": table.id, "title": table.title, "solution": table.solution,
            "temperature": table.temperature, "x": x, "g": g, "saturation": table.saturation}


def result_payload(res):
    if res.method == "all":
        return {"mode": "compare", "result_id": res.pk, **res.history}
    data = {
        "result_id": res.id,
        "method": res.method,
        "method_label": res.algorithm,
        "params": {"a12": res.param_a, "a21": res.param_b},
        "metrics": res.metrics,
        "iterations": res.iterations,
        "exec_time": res.exec_time,
        "converged": res.converged,
        "history": res.history,
        "rows": res.table_data,
        "curve": None,
        "dataset": None,
    }
    conditions = res.metrics.get("pressure") or res.metrics.get("energy")
    if conditions:
        data["dataset"] = {"id": res.table_id, "title": res.title, **conditions}
        data["curve"] = thermo.model_curve(res.param_a, res.param_b, **conditions)
    elif res.table:
        data["curve"] = thermo.model_curve(res.param_a, res.param_b, res.table.temperature)
        data["dataset"] = {"id": res.table.id, "title": res.table.title, "temperature": res.table.temperature}
    return data


def json_error(message, status=400):
    return JsonResponse({"error": ui(message)}, status=status)


# ---------- страницы ----------

def home(request):
    context = {"example": home_example.example(),
               "reference_systems": ReferenceEntry.objects.values("system").distinct().count(),
               "reference": ReferenceEntry.objects.aggregate(n=Count("id"), t_min=Min("temperature"),
                                                             t_max=Max("temperature")),
               "methods": METHOD_CHOICES}
    if request.user.is_authenticated:
        context["recent_results"] = CalculationResult.objects.filter(user=request.user).select_related("table").defer("history", "table_data")[:5]
    return render(request, "home.html", context)


def data_info(request):
    return render(request, "data_info.html", {"analytics_enabled": settings.FIT_ANALYTICS})


# Martínez et al., DOI 10.1021/je0000874, table 1, columns "this work", kPa.
SATURATION = {
    # 1-chlorobutane, ethanol, 1-hexanol (kPa)
    278.15: (4.981, 2.237, .016), 283.15: (6.513, 3.142, .027), 288.15: (8.381, 4.310, .048),
    293.15: (10.694, 5.856, .072), 298.15: (13.499, 7.871, .105), 303.15: (16.971, 10.475, .163),
    308.15: (21.050, 13.776, .248), 313.15: (25.878, 17.956, .367), 318.15: (31.589, 23.067, .520),
    323.15: (38.258, 29.379, .723),
}


@login_required
def crosscheck(request):
    dataset = request.GET.get("dataset")
    table = get_visible_table(request.user, dataset) if dataset and dataset.isdecimal() else None
    return render(request, "crosscheck.html", {
        "table": table, "temperature": table.temperature if table else request.GET.get("temperature", ""),
        "a12": request.GET.get("a12", ""), "a21": request.GET.get("a21", ""),
        "p1": table.p1_sat if table and table.saturation else request.GET.get("p1", ""),
        "p2": table.p2_sat if table and table.saturation else request.GET.get("p2", ""),
        "saturation": SATURATION,
    })


def pressure_conditions(post):
    try:
        values = [float(post.get(k, "").replace(",", ".")) for k in ("temperature", "p1", "p2")]
        if not all(np.isfinite(v) and v > 0 for v in values):
            raise ValueError
        return values
    except ValueError:
        raise forms.ValidationError(ui("Введите положительные конечные температуру и давления насыщения."))


@api_login_required
@require_POST
@limited_calculation
def api_crosscheck(request):
    mode = request.POST.get("mode")
    if mode not in ("energy", "pressure", "parameters"):
        return json_error("Выберите исходную величину.")
    try:
        t, p1, p2 = pressure_conditions(request.POST)
    except forms.ValidationError as exc:
        return json_error(exc.messages[0])
    if mode == "parameters":
        try:
            params = tuple(float(request.POST.get(k, "").replace(",", ".")) for k in ("a12", "a21"))
            if not all(np.isfinite(params)):
                raise ValueError
        except ValueError:
            return json_error("Введите конечные значения A₁₂ и A₂₁.")
    else:
        try:
            points = parse_points(request.POST.get("points", ""), pressure=mode == "pressure",
                                  basis=request.POST.get("basis", "x2"))
        except forms.ValidationError as exc:
            return json_error(" ".join(exc.messages))
        x, y = np.array(points).T
    if mode == "energy":
        try:
            params = thermo.least_squares(x, y, t)
        except (ValueError, np.linalg.LinAlgError) as error:
            return json_error(str(error))
    elif mode == "pressure":
        try:
            validate_pressure_fit(x)
        except forms.ValidationError as exc:
            return json_error(exc.messages[0])
        fit = solver.solve("gauss_step", x, y, None, (p1, p2))
        if not fit.converged:
            return json_error("Достигнут лимит подбора по давлению. Проверьте единицы и порядок компонентов.")
        params = (fit.a12, fit.a21)
    grid = np.linspace(0, 1, 201)
    pressure = thermo.mixture_pressure(*params, grid, p1, p2)
    energy = thermo.ge_model(*params, grid, t)
    if not np.isfinite(energy).all() or not np.isfinite(pressure).all():
        return json_error("Значения выходят за численный диапазон модели.")
    result = {"mode": mode, "params": params, "x": grid.tolist(), "energy": energy.tolist(),
              "pressure": pressure.tolist(), "p1": p1, "p2": p2}
    if mode != "parameters":
        fitted = thermo.ge_model(*params, x, t) if mode == "energy" else thermo.mixture_pressure(*params, x, p1, p2)
        errors = np.abs(fitted - y)
        result.update(rmse=float(np.sqrt(np.mean(errors**2))), max_error=float(errors.max()),
                      worst_x=float(x[np.argmax(errors)]), points=points)
    return JsonResponse(result)


@login_required
def account_data(request):
    error = ""
    if request.method == "POST":
        if request.user.check_password(request.POST.get("password", "")):
            with transaction.atomic():
                user = request.user
                logout(request)
                user.delete()
            messages.success(request, "Аккаунт и личные данные удалены из действующей базы.")
            return redirect("home")
        error = "Проверьте текущий пароль. Аккаунт сохранён."
    return render(request, "auth/account_data.html", {"error": error})


def register(request):
    destination = request.POST.get("next", request.GET.get("next", ""))
    if not destination.startswith("/") or not url_has_allowed_host_and_scheme(
        destination, {request.get_host()}, require_https=request.is_secure()
    ):
        destination = ""
    if request.user.is_authenticated:
        return redirect(destination or "home")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Аккаунт создан.")
        return redirect(destination or "home")
    return render(request, "auth/register.html", {"form": form, "next": destination})


@login_required
def dataset_list(request):
    tables = visible_tables(request.user).annotate(n_points=Count("points")).select_related("owner")
    return render(request, "datasets/list.html", {"tables": tables})


@login_required
def dataset_create(request):
    pressure = request.GET.get("mode") == "pressure"
    initial = {}
    copy_id = request.GET.get("copy")
    if copy_id and request.method == "GET":
        if not copy_id.isdecimal() or len(copy_id) > 18:
            raise Http404
        source = get_visible_table(request.user, copy_id)
        pressure = bool(source.saturation)
        initial = {"title": (("Copy · " if request.LANGUAGE_CODE == "en" else "Копия · ") + source.title)[:200], "solution": source.solution,
                   "temperature": source.temperature,
                   "points": "\n".join(f"{x};{g}" for x,g in zip(*source.xy()))}
        if pressure:
            initial["p1"], initial["p2"] = source.saturation
    result_id = request.GET.get("result")
    if result_id and request.method == "GET":
        if not result_id.isdecimal() or len(result_id) > 18:
            raise Http404
        result = get_object_or_404(CalculationResult, pk=result_id, user=request.user)
        conditions = result.metrics.get("pressure" if pressure else "energy")
        if not conditions:
            raise Http404
        initial = {"temperature": conditions["temperature"], "title": result.title,
                   "points": "\n".join(f"{r['x2']};{r['gexp']}" for r in result.table_data if not r.get("boundary"))}
        if pressure:
            initial["p1"], initial["p2"] = conditions["saturation"]
    form_class = PressureDatasetForm if pressure else DatasetForm
    form = form_class(request.POST or None, request.FILES or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            table = Table.objects.create(owner=request.user, title=d["title"].strip(),
                                         solution=d["solution"].strip(), temperature=d["temperature"],
                                         p1_sat=d.get("p1"), p2_sat=d.get("p2"))
            Point.objects.bulk_create([Point(table=table, x_value=x, y_value=g) for x, g in d["parsed_points"]])
            if not pressure and request.GET.get("from") == "quick-fit":
                fit_analytics.event(request.GET.get("fit_action"), "save")
        messages.success(request, (f"Saved “{table.title}” · {len(d['parsed_points'])} points" if request.LANGUAGE_CODE == "en"
                                   else f"Набор «{table.title}» сохранён: {len(d['parsed_points'])} точек."))
        if pressure:
            return redirect(f"{reverse('calculate')}?mode=pressure&dataset={table.pk}")
        if request.GET.get("mode") == "energy":
            return redirect(f"{reverse('calculate')}?dataset={table.pk}")
        if request.POST.get("after_save") == "compare":
            return redirect(f"{reverse('calculate')}?dataset={table.pk}&method=all")
        return redirect("dataset_detail", pk=table.pk)
    return render(request, "datasets/create.html", {"form": form, "min_points": MIN_POINTS, "max_points": MAX_POINTS,
                  "pressure": pressure, "saturation": SATURATION,
                  "from_quick_fit": not pressure and request.GET.get("from") == "quick-fit"})


@login_required
def compare_isotherms(request, pk):
    first = get_visible_table(request.user, pk)
    if first.saturation:
        raise Http404
    choices = visible_tables(request.user).filter(p1_sat__isnull=True).exclude(pk=pk).exclude(temperature=first.temperature)
    context = {"first": first, "choices": choices}
    selected = request.GET.get("second")
    if selected:
        if not selected.isascii() or not selected.isdecimal() or len(selected) > 18:
            raise Http404
        second = get_object_or_404(choices, pk=int(selected))
        context["second"] = second
        if request.GET.get("ordered") != "yes":
            context["error"] = "Подтвердите одинаковый состав смеси и порядок компонентов."
        else:
            series = []
            for table in (first, second):
                x, ge = table.xy()
                points = [(a, b) for a, b in zip(x, ge) if 0 < a < 1]
                if len(points) < 2:
                    context["error"] = (f"Dataset “{table.title}” needs at least two interior points."
                                        if request.LANGUAGE_CODE == "en" else
                                        f"Для набора «{table.title}» нужны минимум две внутренние точки.")
                    break
                x, ge = zip(*points)
                try:
                    with np.errstate(over="raise", invalid="raise"):
                        a12, a21 = thermo.least_squares(x, ge, table.temperature)
                        grid = np.linspace(min(x), max(x), 201)
                        curve = thermo.ge_model(a12, a21, grid, table.temperature)
                        if not np.isfinite(curve).all():
                            raise ValueError
                except (ValueError, FloatingPointError, np.linalg.LinAlgError):
                    context["error"] = (f"Could not fit “{table.title}”. Check compositions and Gᴱ values."
                                        if request.LANGUAGE_CODE == "en" else
                                        f"Не удалось определить параметры набора «{table.title}». Проверьте составы и значения Gᴱ.")
                    break
                series.append({"temperature": table.temperature, "x": x, "ge": ge, "grid": grid.tolist(),
                               "curve": curve.tolist(), "a12": a12, "a21": a21, "xmin": min(x), "xmax": max(x)})
            else:
                lower = max(s["xmin"] for s in series)
                upper = min(s["xmax"] for s in series)
                context.update(series=series, lower=lower, upper=upper)
                if lower <= upper:
                    compositions = np.linspace(lower, upper, 5 if lower < upper else 1)
                    with np.errstate(over="ignore", invalid="ignore"):
                        enthalpy = thermo.interval_enthalpy(*series, compositions)
                    if np.isfinite(enthalpy).all():
                        context["enthalpy_rows"] = list(zip(compositions, enthalpy))
    if request.method == "POST" and context.get("series"):
        return pin(request, first, second)
    return render(request, "datasets/compare.html", context)


@login_required
def dataset_detail(request, pk):
    table = get_visible_table(request.user, pk)
    if request.method == "POST":
        return pin(request, table)
    results = table.results.filter(user=request.user).defer("history", "table_data")[:20]
    return render(request, "datasets/detail.html", {
        "table": table, "points": table.points.all(), "results": results,
        "can_edit": table.can_edit(request.user), "dataset_json": dataset_payload(table),
        "prefill": {"a12": request.GET.get("a12", ""), "a21": request.GET.get("a21", "")},
    })


@login_required
@require_POST
def dataset_delete(request, pk):
    table = get_visible_table(request.user, pk)
    if not table.can_edit(request.user):
        raise Http404
    title = table.title
    table.delete()
    messages.success(request, f"Deleted “{title}”" if request.LANGUAGE_CODE == "en" else f"Набор «{title}» удалён.")
    return redirect("dataset_list")


@api_login_required
@never_cache
def dataset_preview(request, pk):
    return JsonResponse(dataset_payload(get_visible_table(request.user, pk)))


@login_required
def calculate(request):
    pressure = request.GET.get("mode") == "pressure"
    replay = None
    replay_id = request.GET.get("repeat")
    if replay_id:
        if not replay_id.isdecimal() or len(replay_id) > 18:
            raise Http404
        saved = get_object_or_404(CalculationResult.objects.select_related("table"), pk=replay_id, user=request.user)
        ds = result_payload(saved)["dataset"]
        if not ds:
            raise Http404
        pressure = bool(ds.get("saturation"))
        replay = {"method": saved.method, "temperature": ds["temperature"],
                  "points": "\n".join(f"{r['x2']};{r['gexp']}" for r in saved.table_data if not r.get("boundary"))}
        if pressure:
            replay["p1"], replay["p2"] = ds["saturation"]
    tables = visible_tables(request.user).filter(p1_sat__isnull=not pressure).annotate(n_points=Count("points"))
    selected = request.GET.get("dataset")
    return render(request, "quick_fit.html", {
        "form": IsothermForm(),
        "tables": tables, "methods": METHOD_CHOICES, "pressure_fit": pressure, "saturation": SATURATION,
        "replay": replay, "compare_methods": request.GET.get("method") == "all",
        "selected": int(selected) if selected and selected.isdigit() else None,
    })


HISTORY_STATUSES = {
    "met": ("Критерий выполнен", True),
    "limit": ("Критерий не выполнен", False),
    "unknown": ("Статус не сохранён", None),
}


def history_params(request):
    allowed = {"q", "kind", "method", "temperature", "order", "page", "status"}
    params = QueryDict(mutable=True)
    for key, value in request.GET.items():
        if key in allowed and value.strip():
            params[key] = value.strip()[:200]
    if "status" in params and params["status"] not in HISTORY_STATUSES:
        del params["status"]
    return params


def history_suffix(params):
    return "?" + params.urlencode() if params else ""


@login_required
def result_list(request):
    params = history_params(request)
    results = (CalculationResult.objects.filter(user=request.user).select_related("table")
               .defer("history", "table_data").annotate(
                   temperature=Coalesce(Cast("metrics__energy__temperature", FloatField()),
                                        Cast("metrics__pressure__temperature", FloatField()),
                                        "table__temperature")))
    query = params.get("q", "")
    kind = params.get("kind")
    method = params.get("method", "")
    temperature = params.get("temperature", "")
    temperature_error = False
    if query:
        pattern = re.escape(query)
        methods = METHOD_CHOICES + [("all", "Сравнение пяти методов")]
        matching_methods = [key for key, label in methods if query.casefold() in ui(label).casefold()]
        results = results.filter(Q(title__iregex=pattern) | Q(algorithm__iregex=pattern)
                                 | Q(method__in=matching_methods)
                                 | Q(solution__iregex=pattern) | Q(solution="", table__solution__iregex=pattern))
    if temperature:
        try:
            value = DecimalInput(min_value=0.01, max_value=2000).clean(temperature)
        except forms.ValidationError:
            temperature_error = True
            results = results.none()
        else:
            results = results.filter(temperature=value)
    if kind in ("pressure", "energy"):
        results = results.filter(metrics__has_key="pressure") if kind == "pressure" else results.exclude(metrics__has_key="pressure")
    if method:
        results = results.filter(method=method)
    status = params.get("status")
    if status:
        results = results.filter(converged=HISTORY_STATUSES[status][1])
    if params.get("order") == "old":
        results = results.order_by("created_at", "pk")
    page = Paginator(results, 20).get_page(params.get("page"))
    if "page" in params:
        params["page"] = page.number
    return render(request, "results/list.html", {
        "results": page, "methods": METHOD_CHOICES + [("all", "Сравнение")],
        "method": method, "q": query, "kind": kind, "temperature": temperature,
        "status": status, "statuses": HISTORY_STATUSES,
        "temperature_error": temperature_error, "filtered": bool(method or query or kind or temperature or status),
        "history_params": params, "history_suffix": history_suffix(params),
    })


@login_required
def compare_results(request):
    keys = request.GET.getlist("run")
    if not 2 <= len(keys) <= 5 or len(set(keys)) != len(keys) or any(
            not re.fullmatch(r"[1-9][0-9]{0,17}", key) for key in keys):
        return error_response(request, 400, "Выберите от 2 до 5 разных расчётов.")
    saved = (CalculationResult.objects.filter(user=request.user).select_related("table")
             .defer("history").in_bulk(map(int, keys)))
    if len(saved) != len(keys):
        raise Http404
    runs = [saved[int(key)] for key in keys]
    pressure = bool(runs[0].metrics.get("pressure"))
    series = []
    for run in runs:
        if run.method == "all" or bool(run.metrics.get("pressure")) != pressure:
            return error_response(request, 400, "Выберите одиночные расчёты одной величины.")
        conditions = run.metrics.get("pressure") or run.metrics.get("energy")
        if not conditions:
            if not run.table:
                return error_response(request, 400, "Для расчёта не сохранилась температура.")
            conditions = {"temperature": run.table.temperature}
        run.temperature = conditions["temperature"]
        points = [row for row in run.table_data if not row.get("boundary")]
        series.append({
            "id": run.pk, "temperature": run.temperature,
            "curve": thermo.model_curve(run.param_a, run.param_b, **conditions),
            "x": [row["x2"] for row in points], "y": [row["gexp"] for row in points],
        })
    if request.method == "POST":
        return pin(request, *runs)
    return render(request, "results/compare.html", {
        "runs": runs, "series": series, "quantity": "P" if pressure else "Gᴱ",
        "unit": ui("кПа" if pressure else "Дж/моль"),
        "history_suffix": history_suffix(history_params(request)),
    })


@login_required
def result_detail(request, pk):
    res = get_object_or_404(CalculationResult.objects.select_related("table"), pk=pk, user=request.user)
    if request.method == "POST":
        return pin(request, res)
    return render(request, "results/detail.html", {
        "result": res, "result_json": result_payload(res), "history_suffix": history_suffix(history_params(request)),
    })


@login_required
@require_POST
def result_delete(request, pk):
    get_object_or_404(CalculationResult, pk=pk, user=request.user).delete()
    messages.success(request, "Результат удалён.")
    return redirect(reverse("result_list") + history_suffix(history_params(request)))


@login_required
def result_export(request, pk):
    res = get_object_or_404(CalculationResult, pk=pk, user=request.user)
    kind = request.GET.get("format")
    if kind in {"json", "zip", "docx"}:
        payload = result_payload(res)
        payload["created_at"] = res.created_at.isoformat()
        if kind in {"zip", "docx"}:
            if not payload["dataset"]:
                raise Http404
            sections = request.GET.getlist("section") if "custom" in request.GET else ["chart", "measurements"]
            digits = request.GET.get("digits", "7")
            return export_report(
                payload, kind, result_csv(res).content, request.GET.get("lang", "ru"),
                chart="chart" in sections, measurements="measurements" in sections,
                compact=request.GET.get("layout") == "compact",
                digits=int(digits) if digits in {"4", "5", "6", "7", "8"} else 7,
            )
        return JsonResponse(payload, headers={"Content-Disposition": f'attachment; filename="result-{pk}.json"'})
    return result_csv(res)


def result_csv(res):
    buf = io.StringIO()
    w = csv.writer(buf)
    if res.method == "all":
        dataset = res.history["dataset"]
        w.writerow(["# " + res.title, "T_K", dataset["temperature"]])
        if dataset.get("saturation"):
            w.writerow(["P1_sat_kPa", "P2_sat_kPa"])
            w.writerow(dataset["saturation"])
        quantity = "P_kPa" if dataset.get("saturation") else "GE_J_mol"
        w.writerow(["method", "A12", "A21", "RMSE", "iterations", "seconds", "converged",
                    "x2", "exp_" + quantity, "model_" + quantity, "boundary", "stop_reason", "seed", "rng", "numpy_version"])
        for run in res.history["runs"]:
            for row in run["rows"]:
                w.writerow([run["method"], run["params"]["a12"], run["params"]["a21"], run["metrics"]["rmse"],
                            run["iterations"], run["exec_time"], run["converged"], row["x2"], row["gexp"],
                            row["gmod"], int(bool(row.get("boundary"))),
                            run["metrics"].get("stop_reason", "unknown"), run["metrics"].get("seed", ""),
                            run["metrics"].get("rng", ""), run["metrics"].get("numpy_version", "")])
        return csv_response(buf.getvalue(), f"comparison-{res.pk}.csv")
    w.writerow(["# " + res.title, csv_text(res.algorithm), f"A12={res.param_a}", f"A21={res.param_b}",
                "converged=" + {True: "true", False: "false", None: "unknown"}[res.converged],
                "stop_reason=" + res.metrics.get("stop_reason", "unknown"),
                *(f"{key}={res.metrics[key]}" for key in ("seed", "rng", "numpy_version") if key in res.metrics)])
    if pressure := res.metrics.get("pressure"):
        w.writerow(["T_K", pressure["temperature"], "P1_sat_kPa", pressure["saturation"][0],
                    "P2_sat_kPa", pressure["saturation"][1]])
        w.writerow(["x2", "P_exp_kPa", "P_mod_kPa", "abs_error_kPa", "rel_error_percent", "boundary"])
    else:
        if not res.table_id and (energy := res.metrics.get("energy")):
            w.writerow(["T_K", energy["temperature"]])
        w.writerow(["x2", "GE_exp, J/mol", "GE_mod, J/mol", "abs_error, J/mol", "rel_error, %", "boundary"])
    for r in res.table_data:
        w.writerow([r["x2"], r["gexp"], r["gmod"], "" if r["abs"] is None else r["abs"],
                    "" if r["rel"] is None else r["rel"], int(bool(r.get("boundary")))])
    return csv_response(buf.getvalue(), f"result-{res.pk}.csv")


SUBSTANCES = {"chlorobutane": ("1-хлорбутан", 0), "ethanol": ("Этанол", 1), "hexanol": ("1-гексанол", 2)}
COMPONENT_NAMES = {
    "1-хлорбутан": "1-chlorobutane", "этанол": "ethanol", "1-гексанол": "1-hexanol",
    "1-бутанол": "1-butanol", "2-бутанол": "2-butanol", "1-бромбутан": "1-bromobutane",
    "циклогексан": "cyclohexane", "ацетонитрил": "acetonitrile", "бутаннитрил": "butanenitrile",
    "2-метил-1-пропанол": "2-methyl-1-propanol", "2-метил-2-пропанол": "2-methyl-2-propanol",
    "1,4-диметилпиперазин": "1,4-dimethylpiperazine", "н-гексан": "n-hexane", "н-гептан": "n-heptane",
    "тетраметил-1,3-бутандиамин": "tetramethyl-1,3-butanediamine",
    "3-диэтиламинопропиламин": "3-diethylaminopropylamine", "2-диэтиламиноэтиламин": "2-diethylaminoethylamine",
}


@lru_cache(maxsize=1)
def reference_points():
    return json.loads((Path(__file__).parent / "data/reference_points.json").read_text(encoding="utf-8"))


EXAMPLE_SYSTEM = home_example.SYSTEM


@never_cache
@require_http_methods(["GET", "POST", "HEAD"])
def quick_fit(request):
    if request.method == "POST":
        return quick_fit_submit(request)
    if request.GET.get("new") == "1":
        return fit_page(request, {"form": IsothermForm(), "fit_action": fit_analytics.form_token(request, "own")})
    series = request.GET.get("series")
    if series is None:
        system, temperature = EXAMPLE_SYSTEM, home_example.TEMPERATURE
    else:
        if not series.isascii() or not series.isdecimal() or len(series) > 18:
            raise Http404
        entry = get_object_or_404(ReferenceEntry, pk=int(series))
        system, temperature = entry.system, entry.temperature
    points = reference_points().get(system, {}).get(str(temperature))
    if not points:
        raise Http404
    inputs = {"solution": system, "temperature": temperature,
              "points": "\n".join(f"{x:.15g}; {g:.15g}" for x, g in points)}
    return quick_fit_result(request, IsothermForm(initial=inputs), system, temperature, points,
                            from_reference=True)


def fit_page(request, context):
    if request.user.is_authenticated:
        context.update(tables=visible_tables(request.user).filter(p1_sat__isnull=True).annotate(n_points=Count("points")),
                       methods=METHOD_CHOICES, direct=True)
    return render(request, "quick_fit.html", context)


@limited_calculation
def quick_fit_submit(request):
    data = request.POST
    if request.user.is_authenticated and data.get("dataset"):
        pk = data["dataset"]
        if not pk.isascii() or not pk.isdecimal() or len(pk) > 18:
            raise Http404
        table = get_visible_table(request.user, int(pk))
        if table.saturation:
            raise Http404
        x, g = table.xy()
        data = data.copy()
        data.update({"temperature": str(table.temperature), "solution": table.solution or table.title,
                     "basis": "x2", "points": "\n".join(f"{a};{b}" for a, b in zip(x, g))})
    form = IsothermForm(data, None if data.get("dataset") else request.FILES)
    if form.is_valid():
        data = form.cleaned_data
        try:
            response = quick_fit_result(request, form, data["solution"], data["temperature"], data["parsed_points"])
            name = "export" if request.POST.get("output") == "csv" else "success"
            fit_analytics.event(request.POST.get("fit_action"), name)
            return response
        except (FloatingPointError, OverflowError, np.linalg.LinAlgError):
            form.add_error(None, ui("Расчёт выходит за численный диапазон. Проверьте значения и единицы."))
        except ValueError as error:
            form.add_error(None, ui(str(error)))
    fit_analytics.event(request.POST.get("fit_action"), "failure")
    return fit_page(request, {"form": form, "fit_action": fit_analytics.form_token(request)})


def quick_fit_result(request, form, system, temperature, points, from_reference=False):
    x, g = zip(*points)
    a12, a21 = thermo.least_squares(x, g, temperature)
    rows, metrics = thermo.evaluate(a12, a21, x, g, temperature)
    measured = [r for r in rows if not r["boundary"]]
    if request.method == "POST" and request.POST.get("output") == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["System", "T_K", "A12", "A21", "x2", "GE_exp_J_mol", "GE_model_J_mol",
                         "model_minus_exp_J_mol", "abs_error_J_mol", "rel_error_percent"])
        for r in measured:
            writer.writerow([csv_text(system), temperature, a12, a21, r["x2"], r["gexp"], r["gmod"],
                             r["gmod"] - r["gexp"], r["abs"], r["rel"]])
        return csv_response(buf.getvalue(), f"margules-{temperature:g}K.csv")
    points_text = "\n".join(f"{xi}; {gi}" for xi, gi in points)
    return fit_page(request, {
        "form": form, "system": system, "temperature": temperature, "points_text": points_text,
        "pressure_model": signing.dumps({"system": system, "temperature": temperature,
                                         "a12": a12, "a21": a21, "xmin": min(x), "xmax": max(x)},
                                        salt="main.pressure-check"),
        "a12": a12, "a21": a21, "metrics": metrics, "worst": max(measured, key=lambda r: r["abs"]),
        "plot": {"rows": measured, "curve": thermo.model_curve(a12, a21, temperature),
                 "rt": thermo.R * temperature, "a12": a12, "a21": a21},
        "fit_action": fit_analytics.form_token(request, "example" if from_reference else None),
        "from_reference": from_reference, "martinez": from_reference and system == EXAMPLE_SYSTEM,
    })


@require_http_methods(["GET"])
@never_cache
def quick_fit_transfer(request):
    token = request.GET.get("fit_action", "")
    fit_analytics.event(token, "transfer")
    query = urlencode({"from": "quick-fit", "fit_action": token})
    return redirect(f"{reverse('dataset_create')}?{query}")


@never_cache
@require_POST
@limited_calculation
def pressure_check(request):
    token = request.POST.get("model", "")
    try:
        model = signing.loads(token, salt="main.pressure-check")
    except signing.BadSignature:
        return error_response(request, 400, "Откройте проверку из результата быстрого подбора.")
    form = PressureCheckForm(request.POST if "check" in request.POST else None)
    context = {"form": form, "model": model, "token": token, "saturation": SATURATION}
    if form.is_bound and form.is_valid():
        data = form.cleaned_data
        x, measured = np.array(data["points"]).T
        grid = np.linspace(0, 1, 201)
        args = (model["a12"], model["a21"])
        try:
            predicted = thermo.mixture_pressure(*args, x, data["p1"], data["p2"])
            curve = thermo.mixture_pressure(*args, grid, data["p1"], data["p2"])
            residual = predicted - measured
            scale = max(1., np.max(np.abs(residual)))
            rmse = float(scale * np.sqrt(np.mean((residual / scale) ** 2)))
        except (FloatingPointError, OverflowError):
            form.add_error(None, ui("Прогноз выходит за численный диапазон. Проверьте параметры и давления."))
        else:
            largest = int(np.argmax(np.abs(residual)))
            uncertainty = data["uncertainty"]
            context.update(rmse=rmse, worst_x=x[largest], worst_delta=residual[largest],
                           within=int(np.count_nonzero(np.abs(residual) <= uncertainty)) if uncertainty is not None else None,
                           rows=list(zip(x, measured, predicted, residual)),
                           plot={"grid": grid.tolist(), "curve": curve.tolist(), "x": x.tolist(),
                                 "p": measured.tolist(), "residual": residual.tolist(), "u": data["uncertainty"],
                                 "xmin": model["xmin"], "xmax": model["xmax"]})
    return render(request, "pressure_check.html", context)


@never_cache
@require_http_methods(["GET"])
def search_index(request):
    """Only fetch searchable metadata when the command palette opens."""
    items = []

    def add(group, icon, title, route, *, pk=None, keywords="", **query):
        url = reverse(route, args=[pk] if pk else None)
        if query:
            url += "?" + urlencode(query)
        items.append(dict(group=ui(group), icon=icon, title=title if pk else ui(title), url=url, keywords=keywords))

    if not request.user.is_authenticated:
        add("Разделы", "curve", "Быстрый подбор", "quick_fit", new=1, keywords="csv изотерма")
    add("Разделы", "library", "Справочник смесей", "reference")
    add("Разделы", "pressure", "Давления чистых веществ", "reference", section="pressure")
    if request.user.is_authenticated:
        add("Разделы", "formula", "Расчёт и сравнение методов", "calculate", keywords="параметры оптимизация")
        add("Разделы", "curve", "Пересчёт энергии и давления", "crosscheck")
        add("Разделы", "data", "Наборы данных", "dataset_list")
        add("Разделы", "plus", "Создать набор", "dataset_create", keywords="загрузить добавить")
        add("Разделы", "history", "История расчётов", "result_list")
        add("Разделы", "profile", "Мои данные", "account_data", keywords="профиль аккаунт")
        add("Разделы", "data", "Проекты", "projects", keywords="workspace проекты")
        for pk, name in request.user.projects.values_list("pk", "name"):
            add("Проекты", "data", name, "project_detail", pk=pk)
        tables = Table.objects.filter(owner=request.user).values_list("pk", "title", "solution", "temperature")
        for pk, title, solution, temp in tables:
            add("Мои наборы", "data", f"{title or solution} · {temp:g} K", "dataset_detail",
                pk=pk, keywords=solution)
        results = CalculationResult.objects.filter(user=request.user).values_list("pk", "title", "algorithm")
        for pk, title, algorithm in results:
            add("Мои расчёты", "history", f"{title} · {ui(algorithm)}", "result_detail", pk=pk)
    else:
        add("Разделы", "formula", "Открыть пример", "quick_fit")
        add("Разделы", "profile", "Войти", "login")
    for system in ReferenceEntry.objects.order_by("system").values_list("system", flat=True).distinct():
        aliases = " ".join(ru for ru, en in COMPONENT_NAMES.items() if en in system.casefold())
        add("Смеси", "mixture", system, "reference", system=system, keywords=aliases)
    for key, (name, _) in SUBSTANCES.items():
        add("Давления насыщения", "pressure", name, "reference", section="pressure",
            substance=key, keywords=key)
    return JsonResponse({"items": items})


def reference(request):
    pressure = request.GET.get("section") == "pressure"
    selected = request.GET.get("substance" if pressure else "system")
    query = request.GET.get("q", "").strip()[:200]
    context = {"pressure": pressure, "selected": selected, "query": query,
               "graph": request.GET.get("view") == "graph"}
    if selected:
        if pressure:
            if selected not in SUBSTANCES:
                raise Http404
            name, column = SUBSTANCES[selected]
            rows = sorted((t, v[column]) for t, v in SATURATION.items())
            context.update(name=name, rows=rows)
            if context["graph"]:
                low, high = rows[0][0], rows[-1][0]
                peak = max(p for _, p in rows)
                context.update(low=low, high=high, peak=peak, curve=[
                    (round(64 + 464 * (t - low) / (high - low or 1)),
                     round(226 - 176 * p / (peak or 1)), t, p) for t, p in rows
                ])
        else:
            entries = list(ReferenceEntry.objects.filter(system=selected))
            if not entries:
                raise Http404
            context.update(name=selected, entries=entries)
            points = reference_points().get(selected, {})
            for e in entries:
                e.has_measurements = str(e.temperature) in points
            if context["graph"]:
                context["isotherms"] = [
                    {"temperature": e.temperature, "a12": e.a12, "a21": e.a21,
                     "curve": thermo.model_curve(e.a12, e.a21, e.temperature),
                     "rows": [{"x2": x, "gexp": g} for x, g in points.get(str(e.temperature), [])]}
                    for e in entries
                ]
    else:
        words = dict.fromkeys(query.casefold().replace("+", " ").split())
        if pressure:
            matches = []
            for key, (name, _) in SUBSTANCES.items():
                names = f"{name.casefold()} {key} {COMPONENT_NAMES.get(name.casefold(), '')}"
                if all(word in names for word in words):
                    matches.append({"system": name, "key": key, "n": len(SATURATION),
                                    "t_min": min(SATURATION), "t_max": max(SATURATION)})
        else:
            records = ReferenceEntry.objects.all()
            for word in words:
                condition = Q(system__icontains=word)
                for russian, english in COMPONENT_NAMES.items():
                    if word in russian:
                        condition |= Q(system__icontains=english)
                records = records.filter(condition)
            matches = records.values("system").annotate(n=Count("id"), t_min=Min("temperature"),
                                                        t_max=Max("temperature")).order_by("system")
            context["measured"] = request.GET.get("measured") == "1"
            context["multiple"] = request.GET.get("multiple") == "1"
            if context["multiple"]:
                matches = matches.filter(n__gt=1)
            if context["measured"]:
                matches = matches.filter(system__in=list(reference_points()))
        context["page"] = Paginator(matches, 12).get_page(request.GET.get("page"))
        if not pressure:
            for item in context["page"]:
                item["measured"] = len(reference_points().get(item["system"], {}))
    return render(request, "reference.html", context)


def reference_export(request):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["System", "Temperature", "A12", "A21", "OA", "AA"])
    for e in ReferenceEntry.objects.all():
        w.writerow([csv_text(e.system), e.temperature, e.a12, e.a21, e.abs_error, e.rel_error])
    return csv_response(buf.getvalue(), "reference.csv")


def csv_text(value):
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def csv_response(text, filename):
    resp = HttpResponse("﻿" + text, content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    return resp


# ---------- JSON API ----------

def replay_calculation(saved, request_hash, dataset):
    if saved.request_hash != request_hash:
        return json_error("Этот запуск уже сохранён с другими параметрами. Начните новый расчёт.", 409)
    data = result_payload(saved)
    if saved.method != "all":
        data.update(mode="single", dataset={**dataset, "title": saved.title})
    return JsonResponse(data)


@api_login_required
@require_POST
def api_recover(request):
    try:
        key = UUID(request.POST.get("recovery_id", ""))
    except ValueError:
        return json_error("Неверный идентификатор расчёта.")
    pk = CalculationResult.objects.filter(user=request.user, request_id=key).values_list("pk", flat=True).first()
    return JsonResponse({"result_id": pk})


@api_login_required
@require_POST
@limited_calculation
def api_calculate(request):
    if request.POST.get("owner_id", str(request.user.pk)) != str(request.user.pk):
        return json_error("Аккаунт изменился. Вернитесь в исходный аккаунт или обновите страницу.", 409)
    try:
        request_id = UUID(request.POST["request_id"]) if "request_id" in request.POST else None
    except ValueError:
        return json_error("Неверный идентификатор расчёта.")
    pk, method = request.POST.get("dataset", ""), request.POST.get("method", "")
    pressure = request.POST.get("mode") == "pressure"
    if not pk and request.POST.get("mode") == "energy":
        form = IsothermForm(request.POST, request.FILES)
        if not form.is_valid():
            return json_error(" ".join(f"{ui(form[key].label)}: {ui(error)}" for key, errors in form.errors.items()
                                       for error in errors))
        t = form.cleaned_data["temperature"]
        x, g = zip(*form.cleaned_data["parsed_points"])
        table = None
        solution = form.cleaned_data["solution"]
        dataset = {"title": solution or ui("Избыточная энергия смеси"), "solution": solution,
                   "temperature": t, "x": x, "g": g}
    elif pressure and not pk:
        try:
            t, p1, p2 = pressure_conditions(request.POST)
            text = request.POST.get("points", "")
            if upload := request.FILES.get("file"):
                if upload.size > 1024 * 1024:
                    return json_error("Файл больше 1 МБ.")
                try:
                    text = upload.read().decode("utf-8-sig")
                except UnicodeDecodeError:
                    return json_error("Файл должен быть в кодировке UTF-8.")
            points = parse_points(text, pressure=True, basis=request.POST.get("basis", "x2"))
            x, g = zip(*points)
            validate_pressure_fit(x)
        except forms.ValidationError as exc:
            return json_error(" ".join(exc.messages))
        table = None
        dataset = {"title": f"{ui('Давление смеси')} · {t:g} K", "temperature": t,
                   "saturation": [p1, p2], "x": x, "g": g}
    else:
        if not pk.isdecimal() or len(pk) > 18:
            return json_error("Выберите набор данных.")
        table = visible_tables(request.user).filter(pk=pk, p1_sat__isnull=not pressure).first()
        if table is None:
            return json_error("Набор данных не найден.", 404)
        x, g = table.xy()
        if len(x) < 2:
            return json_error("В наборе меньше двух точек — расчёт невозможен.")
        dataset = dataset_payload(table, x, g)

    if method != "all" and method not in thermo.METHODS:
        return json_error("Выберите метод оптимизации.")

    save = method != "all" or request.POST.get("save_comparison") == "1"
    request_hash = ""
    if request_id and save:
        # Hash validated numbers, not raw CSV, localized labels or session fields.
        inputs = [method, dataset.get("id"), dataset["temperature"], dataset.get("saturation"), x, g]
        request_hash = hashlib.sha256(json.dumps(inputs, allow_nan=False).encode()).hexdigest()
        previous = CalculationResult.objects.filter(user=request.user, request_id=request_id).first()
        if previous:
            return replay_calculation(previous, request_hash, dataset)

    if method == "all":
        runs = [run_method(dataset, key, x, g) for key in thermo.METHODS]
        snapshot = {"dataset": dataset, "runs": runs}
        response = {"mode": "compare", **snapshot}
        if not save:
            return JsonResponse(response)
        # Scalar columns describe the reference run. The snapshot contains every method.
        base = runs[0]
        kind = "pressure" if pressure else "energy"
        values = dict(algorithm="Сравнение пяти методов", history=snapshot, metrics={kind: base["metrics"][kind]},
                      iterations=sum(r["iterations"] for r in runs), exec_time=sum(r["exec_time"] for r in runs),
                      converged=all(r["converged"] for r in runs))
    else:
        base = run_method(dataset, method, x, g)
        response = {"mode": "single", "dataset": dataset, **base}
        values = dict(algorithm=base["method_label"], average_op=base["metrics"]["mean_rel"],
                      metrics=base["metrics"], history=base["history"], iterations=base["iterations"],
                      exec_time=base["exec_time"], converged=base["converged"])

    values.update(table=table, title=dataset["title"], solution=dataset.get("solution", ""),
                  method=method, table_data=base["rows"],
                  param_a=base["params"]["a12"], param_b=base["params"]["a21"], request_hash=request_hash)
    if request_id:
        # Another worker may have committed the same request during optimization.
        saved, created = CalculationResult.objects.get_or_create(
            user=request.user, request_id=request_id, defaults=values)
        if not created:
            return replay_calculation(saved, request_hash, dataset)
    else:
        saved = CalculationResult.objects.create(user=request.user, **values)
    return JsonResponse({**response, "result_id": saved.pk})


@api_login_required
@require_POST
@limited_calculation
def api_evaluate(request, pk):
    table = visible_tables(request.user).filter(pk=pk).first()
    if table is None:
        return json_error("Набор данных не найден.", 404)
    form = EvaluateForm(request.POST)
    if not form.is_valid():
        return json_error("Параметры A12 и A21 должны быть числами от −50 до 50.")
    a12, a21 = form.cleaned_data["a12"], form.cleaned_data["a21"]
    x, g = table.xy()
    rows, metrics = thermo.evaluate(a12, a21, x, g, table.temperature, saturation=table.saturation)
    return JsonResponse({"params": {"a12": a12, "a21": a21}, "rows": rows, "metrics": metrics,
                         "curve": thermo.model_curve(a12, a21, table.temperature, saturation=table.saturation)})
