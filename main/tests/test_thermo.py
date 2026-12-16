"""Вычислительное ядро: модель, метрики и сходимость пяти методов.

Модель G^E линейна по A12, A21, поэтому МНК имеет точное решение — оно служит эталоном."""
import math

import numpy as np
from django.test import SimpleTestCase, override_settings

from main import solver, thermo


class SolverTraceTests(SimpleTestCase):
    @override_settings(SOLVER_PROCESS=True)
    def test_process_matches_inline_for_both_quantities(self):
        self.addCleanup(solver._pool.cache_clear)
        self.addCleanup(solver._pool().shutdown)
        pressure = thermo.mixture_pressure(2.1, 1.4, X, 18., 30.)
        for values, saturation in [(G, None), (pressure, (18., 30.))]:
            for method in thermo.METHODS:
                with self.subTest(method=method, pressure=bool(saturation)):
                    args = (method, X, values, T, saturation)
                    with override_settings(SOLVER_PROCESS=False):
                        inline = solver.solve(*args, seed=42)
                    isolated = solver.solve(*args, seed=42)
                    inline.exec_time = isolated.exec_time = 0
                    self.assertEqual(inline, isolated)

    def test_replay_with_recorded_seed(self):
        for optimize, args in [(thermo.optimize, (X, G, T)),
                               (thermo.optimize_pressure, (X, G, 10., 20.))]:
            original = optimize("annealing", *args)
            self.assertIsInstance(original.seed, int)
            self.assertEqual(original.stop_reason, "cooling_complete")
            replay = optimize("annealing", *args, seed=original.seed)
            self.assertEqual((original.a12, original.a21, original.history),
                             (replay.a12, replay.a21, replay.history))

    def test_annealing_limit_preserves_zero_seed(self):
        result = thermo.optimize("annealing", X, G, T, max_iter=2, seed=0)
        self.assertEqual((result.seed, result.iterations, result.stop_reason),
                         (0, 2, "iteration_limit"))
        self.assertFalse(result.converged)

# 1-хлорбутан (1) + этанол (2), 278.15 K — набор из рабочей БД проекта
X = [0.0697, 0.096, 0.1038, 0.1312, 0.1325, 0.216, 0.2739, 0.4069, 0.4984, 0.5977,
     0.6275, 0.702, 0.7197, 0.8078, 0.8115, 0.9187]
G = [407, 523, 554, 654, 659, 888, 995, 1116, 1112, 1036, 999, 880, 846, 643, 634, 307]
T = 278.15

# Допуск по параметрам: у Гаусса сетка шага 0,001, у остальных — критерии сходимости
PARAM_TOL = {"gauss": 2e-3, "gauss_step": 1e-4, "gradient": 1e-5, "gradient_step": 1e-5, "annealing": 5e-4}


def run(method, x, g, t):
    kwargs = {"seed": 7} if method == "annealing" else {}
    return thermo.optimize(method, x, g, t, **kwargs)


class ModelTests(SimpleTestCase):
    def test_activity_and_pressure_share_energy_parameters(self):
        x = np.array([0, 0.1, 0.45, 0.8, 1])
        ln1, ln2 = thermo.log_activity_coefficients(1.3, -0.4, x)
        np.testing.assert_allclose(thermo.R * T * ((1-x)*ln1 + x*ln2), thermo.ge_model(1.3, -0.4, x, T))
        pressure = thermo.mixture_pressure(1.3, -0.4, x, 12, 5)
        np.testing.assert_allclose(pressure[[0, -1]], [12, 5])
        np.testing.assert_allclose(pressure, thermo.mixture_pressure(-0.4, 1.3, 1-x, 5, 12))

    def test_boundaries_are_zero(self):
        # физический смысл: для чистых компонентов избыточная энергия равна нулю
        self.assertEqual(thermo.ge_model(1.3, -0.4, 0.0, 300), 0)
        self.assertEqual(thermo.ge_model(1.3, -0.4, 1.0, 300), 0)

    def test_formula_matches_nir_eq3(self):
        a12, a21, x2, t = 0.4, 0.3, 0.25, 298.15
        x1 = 1 - x2
        expected = thermo.R * t * x1 * x2 * (x1 * a12 + x2 * a21)
        self.assertAlmostEqual(float(thermo.ge_model(a12, a21, x2, t)), expected, places=10)

    def test_symmetric_parameters_give_symmetric_curve(self):
        self.assertAlmostEqual(float(thermo.ge_model(0.5, 0.5, 0.2, 300)), float(thermo.ge_model(0.5, 0.5, 0.8, 300)))

    def test_analytic_gradient_matches_finite_difference(self):
        f = thermo.Objective(X, G, T)
        a, b, h = 1.7, 0.9, 1e-6
        num = [(f(a + h, b) - f(a - h, b)) / (2 * h), (f(a, b + h) - f(a, b - h)) / (2 * h)]
        np.testing.assert_allclose(f.gradient(a, b), num, rtol=1e-6)

    def test_empty_data_is_rejected(self):
        with self.assertRaises(ValueError):
            thermo.Objective([], [], 300)


class ConvergenceTests(SimpleTestCase):
    def test_adaptive_gradient_recovers_minimum_with_nonzero_residuals(self):
        x = [0.21234567890123, 0.5, 0.8]
        g = [320.1234567890123, 500, 320]
        t = 298.15003456789
        result = thermo.optimize("gradient_step", x, g, t, max_iter=1000)
        self.assertTrue(result.converged)
        np.testing.assert_allclose([result.a12, result.a21], thermo.least_squares(x, g, t), rtol=1e-8)

    def test_all_methods_reach_least_squares_optimum_on_real_data(self):
        exact = thermo.least_squares(X, G, T)
        f = thermo.Objective(X, G, T)
        for method in thermo.METHODS:
            with self.subTest(method=method):
                r = run(method, X, G, T)
                self.assertTrue(r.converged)
                self.assertAlmostEqual(r.a12, exact[0], delta=PARAM_TOL[method])
                self.assertAlmostEqual(r.a21, exact[1], delta=PARAM_TOL[method])
                self.assertLess(f(r.a12, r.a21) / f(*exact), 1.0001)

    def test_all_methods_recover_known_parameters(self):
        x = np.linspace(0.05, 0.95, 15)
        for a12, a21, t in [(0.433, 0.331, 273.15), (-0.6, 0.9, 320.0), (1.105, 0.884, 303.15)]:
            g = thermo.ge_model(a12, a21, x, t)
            for method in thermo.METHODS:
                with self.subTest(params=(a12, a21), method=method):
                    r = run(method, x, g, t)
                    self.assertAlmostEqual(r.a12, a12, delta=PARAM_TOL[method])
                    self.assertAlmostEqual(r.a21, a21, delta=PARAM_TOL[method])

    def test_real_data_error_within_supervisor_criterion(self):
        r = run("gradient_step", X, G, T)
        _, metrics = thermo.evaluate(r.a12, r.a21, X, G, T)
        self.assertLess(metrics["mean_rel"], 7.0)

    def test_annealing_is_reproducible_with_seed(self):
        r1, r2 = run("annealing", X, G, T), run("annealing", X, G, T)
        self.assertEqual((r1.a12, r1.a21), (r2.a12, r2.a21))

    def test_history_is_thinned_and_monotone_for_descent_methods(self):
        for method in ("gauss", "gauss_step", "gradient_step", "annealing"):
            with self.subTest(method=method):
                h = run(method, X, G, T).history
                self.assertLessEqual(len(h["f"]), thermo.HISTORY_LIMIT)
                self.assertEqual(len(h["it"]), len(h["f"]))
                self.assertTrue(all(b <= a + 1e-9 for a, b in zip(h["f"], h["f"][1:])))

    def test_unknown_method(self):
        with self.assertRaises(ValueError):
            thermo.optimize("newton", X, G, T)


class EvaluateTests(SimpleTestCase):
    def test_boundary_rows_shown_but_excluded_from_means(self):
        rows, m = thermo.evaluate(2.48, 1.5, X, G, T)
        self.assertEqual(len(rows), len(X) + 2)
        self.assertTrue(rows[0]["boundary"] and rows[-1]["boundary"])
        self.assertEqual((rows[0]["x2"], rows[-1]["x2"]), (0.0, 1.0))
        rel = [r["rel"] for r in rows if not r["boundary"]]
        self.assertAlmostEqual(m["mean_rel"], sum(rel) / len(X))  # ур. (13): деление на N
        self.assertEqual(m["n"], len(X))

    def test_metrics_match_nir_formulas(self):
        a12, a21 = 2.4, 1.6
        gmod = thermo.ge_model(a12, a21, X, T)
        _, m = thermo.evaluate(a12, a21, X, G, T)
        self.assertAlmostEqual(m["mean_abs"], float(np.mean(np.abs(gmod - G))))
        self.assertAlmostEqual(m["mean_rel"], float(np.mean(np.abs(gmod - G) / np.abs(G)) * 100))
        self.assertAlmostEqual(m["rmse"], math.sqrt(float(np.mean((gmod - G) ** 2))))

    def test_zero_experimental_value_does_not_crash(self):
        rows, m = thermo.evaluate(0.5, 0.5, [0.2, 0.5, 0.8], [0.0, 600.0, 300.0], 300)
        self.assertIsNone(rows[1]["rel"])
        self.assertTrue(math.isfinite(m["mean_rel"]))

    def test_linear_trend(self):
        tr = thermo.linear_trend([280, 300, 320], [1.0, 0.8, 0.6])
        self.assertAlmostEqual(tr["slope"], -0.01)
        self.assertAlmostEqual(tr["r2"], 1.0)
        self.assertIsNone(thermo.linear_trend([300, 300], [1, 2]))
