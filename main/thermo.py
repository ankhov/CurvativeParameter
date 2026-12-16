"""Вычислительное ядро: модель Маргулеса (НИР, разд. 1–4) и пять методов оптимизации.

Обозначения: x — мольная доля второго компонента (x2), x1 = 1 - x,
G^E = RT·x1·x2·(x1·A12 + x2·A21)  (ур. 3), целевая функция — средний квадрат
отклонения G^E (МНК, ур. 7 при λ = 0). Модуль не зависит от Django.
"""
import math
import secrets
import time
from dataclasses import dataclass, field

import numpy as np

R = 8.314462618  # Дж/(моль·К)
HISTORY_LIMIT = 400  # точек истории сходимости, отдаваемых в интерфейс


def ge_model(a12, a21, x, temperature):
    """Избыточная энергия Гиббса, Дж/моль. Равна нулю при x = 0 и x = 1."""
    x = np.asarray(x, dtype=float)
    x1 = 1.0 - x
    return R * temperature * x1 * x * (x1 * a12 + x * a21)


def log_activity_coefficients(a12, a21, x):
    """ln γ₁ и ln γ₂ из той же Gᴱ/(RT), что и ge_model; x — доля компонента 2."""
    x2 = np.asarray(x, dtype=float)
    x1 = 1.0 - x2
    delta = a12 - a21
    return x2**2 * (a21 + 2*x1*delta), x1**2 * (a12 - 2*x2*delta)


def mixture_pressure(a12, a21, x, p1_sat, p2_sat):
    """Полное давление по модифицированному закону Рауля при идеальной паровой фазе."""
    if not all(math.isfinite(p) and p > 0 for p in (p1_sat, p2_sat)):
        raise ValueError("Давления насыщенного пара должны быть положительными и конечными.")
    x2 = np.asarray(x, dtype=float)
    if not np.all(np.isfinite(x2) & (x2 >= 0) & (x2 <= 1)):
        raise ValueError("Мольная доля должна лежать в интервале [0, 1].")
    ln1, ln2 = log_activity_coefficients(a12, a21, x2)
    return (1-x2)*p1_sat*np.exp(ln1) + x2*p2_sat*np.exp(ln2)


class Objective:
    """F(A12, A21) = mean((G_mod - G_exp)^2) и её аналитический градиент."""

    def __init__(self, x, g, temperature):
        self.x = np.asarray(x, dtype=float)
        self.g = np.asarray(g, dtype=float)
        if self.x.size == 0:
            raise ValueError("Нет экспериментальных точек")
        x1 = 1.0 - self.x
        rt = R * temperature
        # G^E линейна по параметрам: G = M @ [A12, A21]
        self.m = np.column_stack((rt * x1 * self.x * x1, rt * x1 * self.x * self.x))
        self.n = self.x.size
        self.evaluations = 0

    def __call__(self, a12, a21):
        self.evaluations += 1
        r = self.m[:, 0] * a12 + self.m[:, 1] * a21 - self.g
        return float(r @ r) / self.n

    def gradient(self, a12, a21):
        r = self.m[:, 0] * a12 + self.m[:, 1] * a21 - self.g
        return 2.0 * (self.m.T @ r) / self.n

    def lipschitz(self):
        """Наибольшее собственное число гессиана 2·MᵀM/N — константа Липшица градиента."""
        return float(np.linalg.eigvalsh(2.0 * self.m.T @ self.m / self.n)[-1])


@dataclass
class OptResult:
    a12: float
    a21: float
    iterations: int
    exec_time: float = 0.0
    history: list = field(default_factory=list)
    converged: bool = True
    stop_reason: str = "unknown"
    seed: int | None = None


def _thin(history):
    """История F по итерациям, прореженная до HISTORY_LIMIT точек: {"it": [...], "f": [...]}."""
    idx = np.unique(np.linspace(0, len(history) - 1, min(len(history), HISTORY_LIMIT)).round().astype(int))
    return {"it": idx.tolist(), "f": [float(history[i]) for i in idx]}


# --- 4.1 Метод Гаусса (покоординатный спуск с постоянным шагом, Прил. А.1.1) ---
def gauss(f, start=(1.0, 1.0), step=1e-3, max_iter=200_000):
    """За итерацию — шаг ±step по A12, затем по A21. Стоп: ни один шаг не уменьшает F."""
    p = [float(start[0]), float(start[1])]
    cur = f(*p)
    history = [cur]
    for it in range(1, max_iter + 1):
        prev = cur
        for i in (0, 1):
            for sign in (1.0, -1.0):
                trial = p.copy()
                trial[i] += sign * step
                val = f(*trial)
                if val < cur:
                    p, cur = trial, val
                    break
        history.append(cur)
        if cur == prev:
            return OptResult(p[0], p[1], it, history=history, stop_reason="no_improvement")
    return OptResult(p[0], p[1], max_iter, history=history, converged=False, stop_reason="iteration_limit")


# --- 4.2 Метод Гаусса с коррекцией шага (Прил. А.1.2) ---
def gauss_step(f, start=(1.0, 1.0), step=1e-3, grow=1.01, shrink=0.5,
               iter_max=10, min_step=1e-7, max_iter=200_000):
    """После iter_max успешных шагов подряд по координате шаг растёт в grow раз,
    при неудаче в обе стороны — уменьшается в shrink раз. Стоп: все шаги < min_step."""
    p = [float(start[0]), float(start[1])]
    steps = [step, step]
    streak = [0, 0]
    direction = [1.0, 1.0]
    cur = f(*p)
    history = [cur]
    for it in range(1, max_iter + 1):
        for i in (0, 1):
            for sign in (direction[i], -direction[i]):
                trial = p.copy()
                trial[i] += sign * steps[i]
                val = f(*trial)
                if val < cur:
                    if sign != direction[i]:
                        direction[i], streak[i] = sign, 0
                    p, cur = trial, val
                    streak[i] += 1
                    if streak[i] >= iter_max:
                        steps[i] *= grow
                    break
            else:
                steps[i] *= shrink
                streak[i] = 0
        history.append(cur)
        if max(steps) < min_step:
            return OptResult(p[0], p[1], it, history=history, stop_reason="step_tolerance")
    return OptResult(p[0], p[1], max_iter, history=history, converged=False, stop_reason="iteration_limit")


# --- 4.3 Градиентный спуск, ур. (17): A ← A − α∇F ---
def gradient(f, start=(1.0, 1.0), rtol=1e-9, max_iter=200_000):
    """Постоянный шаг α = 1/L (L — константа Липшица ∇F) гарантирует убывание F
    при любом масштабе данных; шаг из НИР (5e-4) для G^E в Дж/моль расходится."""
    p = np.array(start, dtype=float)
    alpha = 1.0 / f.lipschitz()
    g0 = np.linalg.norm(f.gradient(*p))
    history = [f(*p)]
    for it in range(1, max_iter + 1):
        grad = f.gradient(*p)
        if np.linalg.norm(grad) <= rtol * g0:
            return OptResult(p[0], p[1], it - 1, history=history, stop_reason="gradient_tolerance")
        p -= alpha * grad
        history.append(f(*p))
    return OptResult(p[0], p[1], max_iter, history=history, converged=False, stop_reason="iteration_limit")


# --- 4.4 Градиентный спуск с коррекцией шага, ур. (18), Прил. А.2.2 ---
def gradient_step(f, start=(1.0, 1.0), alpha=None, grow=1.05, shrink=0.5,
                  rtol=1e-9, max_iter=200_000):
    """При улучшении α ← α·grow, при ухудшении α ← α·shrink и откат шага."""
    p = np.array(start, dtype=float)
    alpha = alpha if alpha is not None else 0.1 / f.lipschitz()
    cur = f(*p)
    g0 = np.linalg.norm(f.gradient(*p))
    history = [cur]
    for it in range(1, max_iter + 1):
        grad = f.gradient(*p)
        if np.linalg.norm(grad) <= rtol * g0:
            return OptResult(p[0], p[1], it - 1, history=history, stop_reason="gradient_tolerance")
        trial = p - alpha * grad
        # For quadratic MSE the change is exact in real arithmetic. Comparing
        # two rounded MSE values can hide a downhill step near the optimum.
        step = trial - p
        delta_g = f.m @ step
        if grad @ step + (delta_g @ delta_g) / f.n < 0:
            p, cur = trial, f(*trial)
            alpha *= grow
        else:
            alpha *= shrink
        history.append(cur)
    return OptResult(p[0], p[1], max_iter, history=history, converged=False, stop_reason="iteration_limit")


# --- 4.5 Имитация отжига, ур. (19), Прил. А.3 ---
def annealing(f, start=(2.0, 2.0), t_init=5.0, t_min=1e-6, cooling=0.999,
              radius=1.0, bounds=(-10.0, 10.0), seed=None, max_iter=200_000):
    """Критерий Метрополиса P = exp(-(F_new - F_old)/T). F нормируется на mean(G_exp²),
    чтобы температура была безразмерной. Радиус соседства убывает как √(T/T0),
    поэтому к концу охлаждения поиск становится локальным. Возвращается лучшая точка."""
    if seed is None:
        seed = secrets.randbits(32)
    rng = np.random.Generator(np.random.PCG64(seed))
    scale = float(np.mean(f.g ** 2)) or 1.0
    lo, hi = bounds
    cur_p = np.clip(np.array(start, dtype=float), lo, hi)
    cur = f(*cur_p) / scale
    best_p, best = cur_p.copy(), cur
    history = [best * scale]
    t, it = t_init, 0
    while t > t_min and it < max_iter:
        it += 1
        cand = np.clip(cur_p + rng.normal(0.0, radius * math.sqrt(t / t_init), 2), lo, hi)
        val = f(*cand) / scale
        if val <= cur or rng.random() < math.exp((cur - val) / t):
            cur_p, cur = cand, val
            if cur < best:
                best_p, best = cur_p.copy(), cur
        history.append(best * scale)
        t *= cooling
    return OptResult(best_p[0], best_p[1], it, history=history, seed=seed,
                     converged=t <= t_min,
                     stop_reason="cooling_complete" if t <= t_min else "iteration_limit")


METHODS = {
    "gauss": ("Метод Гаусса", gauss),
    "gauss_step": ("Метод Гаусса с коррекцией шага", gauss_step),
    "gradient": ("Градиентный спуск", gradient),
    "gradient_step": ("Градиентный спуск с коррекцией шага", gradient_step),
    "annealing": ("Имитация отжига", annealing),
}


class PressureObjective:
    """Средний квадрат ошибки давления, кПа². Логарифмы γ линейны по A."""
    def __init__(self, x, pressure, p1, p2):
        x = np.asarray(x, dtype=float)
        self.g = np.asarray(pressure, dtype=float)
        self.weights = np.array([(1 - x) * p1, x * p2])
        self.da = np.array(log_activity_coefficients(1, 0, x))
        self.db = np.array(log_activity_coefficients(0, 1, x))

    def parts(self, a, b):
        return self.weights * np.exp(a * self.da + b * self.db)

    def __call__(self, a, b):
        residual = self.parts(a, b).sum(axis=0) - self.g
        return float(residual @ residual) / self.g.size

    def derivatives(self, a, b):
        parts = self.parts(a, b)
        residual = parts.sum(axis=0) - self.g
        jac = np.array([(parts * d).sum(axis=0) for d in (self.da, self.db)])
        return 2 * (jac @ residual) / self.g.size, 2 * (jac @ jac.T) / self.g.size


def pressure_gradient(f, adaptive, max_iter):
    """Локальный шаг по матрице Гаусса — Ньютона с проверкой убывания F."""
    p = np.ones(2)
    history = [f(*p)]
    for it in range(max_iter):
        grad, curvature = f.derivatives(*p)
        norm = np.linalg.norm(grad)
        if it == 0:
            tolerance = norm * 1e-8
            alpha = 1 / max(np.linalg.eigvalsh(curvature)[-1], np.finfo(float).tiny)
        if norm <= tolerance:
            return OptResult(*p, it, history=history, stop_reason="gradient_tolerance")
        trial = p - alpha * grad
        value = f(*trial)
        if value < history[-1]:
            p = trial
            if adaptive:
                alpha *= 1.05
        else:
            if np.array_equal(p, trial):
                return OptResult(*p, it, history=history, converged=False, stop_reason="stagnation")
            alpha *= 0.5
        history.append(min(history[-1], value))
    return OptResult(*p, len(history) - 1, history=history, converged=False, stop_reason="iteration_limit")


def optimize_pressure(method, x, pressure, p1, p2, *, seed=None):
    f = PressureObjective(x, pressure, p1, p2)
    started = time.perf_counter()
    with np.errstate(over="ignore", invalid="ignore"):
        if method in ("gradient", "gradient_step"):
            result = pressure_gradient(f, method == "gradient_step", max_iter=10000)
        elif method == "annealing":
            result = annealing(f, seed=seed)
        else:
            result = METHODS[method][1](f, max_iter=10000)
    result.exec_time = time.perf_counter() - started
    result.history = _thin(result.history)
    return result


def optimize(method, x, g, temperature, **kwargs):
    if method not in METHODS:
        raise ValueError(f"Неизвестный метод: {method}")
    f = Objective(x, g, temperature)
    started = time.perf_counter()
    result = METHODS[method][1](f, **kwargs)
    result.exec_time = time.perf_counter() - started
    result.history = _thin(result.history)
    return result


def evaluate(a12, a21, x, g, temperature, *, saturation=None):
    """Таблица сравнения и погрешности по ур. (11)–(14).

    Граничные точки x = 0 и x = 1 (G^E = 0 по построению модели) добавляются в таблицу
    как физическое граничное условие, но не входят в средние: это не измерения,
    а относительная погрешность в них 0/0."""
    x = np.asarray(x, dtype=float)
    g = np.asarray(g, dtype=float)
    gmod = (mixture_pressure(a12, a21, x, *saturation) if saturation
            else ge_model(a12, a21, x, temperature))
    abs_err = np.abs(gmod - g)
    nonzero = g != 0
    rel_err = np.full_like(g, np.nan)
    rel_err[nonzero] = abs_err[nonzero] / np.abs(g[nonzero]) * 100.0

    rows = []
    if not saturation:
        rows.append({"x2": 0.0, "gexp": 0.0, "gmod": 0.0, "abs": None, "rel": None, "boundary": True})
    rows += [
        {"x2": float(xi), "gexp": float(gi), "gmod": float(mi), "abs": float(ai),
         "rel": None if math.isnan(ri) else float(ri), "boundary": False}
        for xi, gi, mi, ai, ri in zip(x, g, gmod, abs_err, rel_err)
    ]
    minimum_rmse = None
    valid_rel = rel_err[nonzero]
    if not saturation:
        rows.append({"x2": 1.0, "gexp": 0.0, "gmod": 0.0, "abs": None, "rel": None, "boundary": True})

        try:
            optimum = least_squares(x, g, temperature)
        except ValueError:
            minimum_rmse = None
        else:
            residual = ge_model(*optimum, x, temperature) - g
            minimum_rmse = float(np.sqrt(np.mean(residual ** 2)))

    metrics = {
        "minimum_rmse": minimum_rmse,
        "n": int(x.size),
        "mean_rel": float(valid_rel.mean()) if valid_rel.size else None,
        "max_rel": float(valid_rel.max()) if valid_rel.size else None,
        "mean_abs": float(abs_err.mean()),
        "rmse": float(math.sqrt(np.mean((gmod - g) ** 2))),
    }
    return rows, metrics


def model_curve(a12, a21, temperature, points=201, *, saturation=None):
    xs = np.linspace(0.0, 1.0, points)
    if saturation:
        return {"x": xs.tolist(), "y": mixture_pressure(a12, a21, xs, *saturation).tolist()}
    return {"x": xs.round(5).tolist(), "y": ge_model(a12, a21, xs, temperature).tolist()}


def least_squares(x, g, temperature):
    """Прямой МНК-подбор двух определимых параметров при заданной температуре."""
    f = Objective(x, g, temperature)
    sol, _, rank, _ = np.linalg.lstsq(f.m, f.g, rcond=None)
    if rank < 2:
        raise ValueError("Для подбора двух параметров нужны более различающиеся значения x₂.")
    return float(sol[0]), float(sol[1])


def interval_enthalpy(first, second, x):
    """Секущая Gᴱ/T по 1/T при постоянных давлении и составе, Дж/моль."""
    t1, t2 = first["temperature"], second["temperature"]
    # Разности параметров сохраняют точность при близких температурах.
    a12 = (second["a12"] - first["a12"]) * t1 / (t1 - t2)
    a21 = (second["a21"] - first["a21"]) * t1 / (t1 - t2)
    return ge_model(a12, a21, x, t2)


def linear_trend(t, y):
    """Линейная аппроксимация y(T) для справочника: наклон, свободный член, R²."""
    t = np.asarray(t, dtype=float)
    y = np.asarray(y, dtype=float)
    if t.size < 3 or np.ptp(t) == 0:
        return None
    slope, intercept = np.polyfit(t, y, 1)
    pred = slope * t + intercept
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = 1.0 - float(np.sum((y - pred) ** 2)) / ss_tot if ss_tot else 1.0
    return {"slope": float(slope), "intercept": float(intercept), "r2": r2}
