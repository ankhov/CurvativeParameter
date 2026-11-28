"""Martínez et al., DOI 10.1021/je0000874, tables 1–2, page 536."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from main import thermo


# 1-chlorobutane (1) + ethanol (2), 278.15 K. Table 1, columns b (this work).
T, P1, P2 = 278.15, 4.981, 2.237
# Table 2: ethanol mole fraction, measured total pressure (kPa), derived GE (J/mol).
X, P, G = np.array([
    (0.0697, 6.041, 407), (0.0960, 6.083, 523), (0.1038, 6.115, 554),
    (0.1312, 6.129, 654), (0.1325, 6.115, 659), (0.2160, 6.173, 888),
    (0.2739, 6.171, 995), (0.4069, 6.133, 1116), (0.4984, 6.062, 1112),
    (0.5977, 5.922, 1036), (0.6275, 5.877, 999), (0.7020, 5.641, 880),
    (0.7197, 5.601, 846), (0.8078, 5.074, 643), (0.8115, 5.050, 634),
    (0.9187, 3.876, 307),
]).T


def pressure_mse(a12, a21):
    return np.mean((thermo.mixture_pressure(a12, a21, X, P1, P2) - P)**2)


if __name__ == "__main__":
    fit = thermo.gauss_step(pressure_mse)
    if not fit.converged:
        raise RuntimeError("Pressure fit reached iteration limit")
    print("fit   A12       A21       RMSE_P(kPa)  RMSE_GE(J/mol)")
    for label, params in [("GE", thermo.least_squares(X, G, T)), ("P", (fit.a12, fit.a21))]:
        energy_rmse = np.sqrt(np.mean((thermo.ge_model(*params, X, T) - G)**2))
        print(f"{label:3}  {params[0]:.6f}  {params[1]:.6f}  {np.sqrt(pressure_mse(*params)):.6f}     {energy_rmse:.3f}")
