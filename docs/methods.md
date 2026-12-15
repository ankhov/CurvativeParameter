# Fitting the two-parameter Margules model

[Implementation](../main/thermo.py) · [Russian technical notes](model.md) · [Reference example](../main/data/home_example.json)

## Composition and coefficients

Let $x=x_2$ denote the mole fraction of component 2 and $u=1-x$ the mole fraction of component 1. For input in $x_1$, convert once with $x_2=1-x_1$. Keep the component order and both saturation pressures unchanged.

$$
G^E = RTux(u A_{12}+x A_{21})
$$

Temperature is in kelvin. $R=8.314462618$ J mol⁻¹ K⁻¹ and both parameters are dimensionless. The coefficient convention is important when exchanging data with other implementations.

## Energy objective

For each observation construct the row $M_i=RT[u_i^2 x_i, u_i x_i^2]$. Write $a=(A_{12},A_{21})^T$ and $g$ for the column of tabulated energies.

$$
F(a)=\frac{\lVert Ma-g\rVert^2}{N},\quad
\nabla F=\frac{2M^T(Ma-g)}{N},\quad H=\frac{2M^TM}{N}
$$

Quick fit uses `numpy.linalg.lstsq`. A rank below two means the data cannot identify both coefficients. Even at full rank, narrowly spaced compositions may yield sensitive estimates. The direct solution provides a baseline for comparing iterative fits.

## Pressure objective

For the same parameter convention, the model gives

$$
\ln\gamma_1=x^2[A_{21}+2u(A_{12}-A_{21})]
$$

$$
\ln\gamma_2=u^2[A_{12}-2x(A_{12}-A_{21})]
$$

Under the ideal-vapor assumption, $P=u\gamma_1P_1^{sat}+x\gamma_2P_2^{sat}$. Supply both saturation pressures in kPa at the isotherm temperature. The objective is the mean squared pressure residual. Exponentiation makes this problem nonlinear. The pressure gradient uses analytical derivatives and a Gauss–Newton initial step estimate. Energy and pressure fits generally yield different parameters.

## Iterative comparison

| Implementation | Energy fit update |
|---|---|
| `gauss` | Try coordinate moves of ±0.001. Stop after a sweep with no improvement. |
| `gauss_step` | Grow the step after ten successes. Halve it on failure. Stop below 10⁻⁷. |
| `gradient` | Use the reciprocal of the largest Hessian eigenvalue as the fixed step. |
| `gradient_step` | Start at 0.1 times the fixed step. Multiply by 1.05 on improvement and by 0.5 after rejection. |
| `annealing` | Compare normalized losses with the Metropolis criterion. Cool from 5 by a factor of 0.999 per step. Keep the best solution visited. |

The energy gradient methods use a relative gradient tolerance of 10⁻⁹. A truncated run can reach the iteration limit before convergence. The pressure gradient variants both backtrack. Counts depend on initialization and stopping conditions. Compare wall time and final loss as well as iterations.

## Reading residuals

For an observed value $y_i$, the signed residual is $r_i=\hat y_i-y_i$. A positive value means overprediction. RMSE is $\sqrt{\sum_i r_i^2/N}$. Mean absolute error is $\sum_i |r_i|/N$. Relative errors omit zeros in the denominator. The two synthetic pure-component energy endpoints are excluded from fit metrics.

## Reproduce the example

From the repository root, with dependencies installed, run this in Python.

```python
from main import home_example, thermo

series = home_example.example()
x, g = zip(*series["points"])
a, b = thermo.least_squares(x, g, series["temperature"])
rows, metrics = thermo.evaluate(a, b, x, g, series["temperature"])
print(round(a, 4), round(b, 4), round(metrics["rmse"], 2))
for name, samples in home_example.build(series["points"])["methods"].items():
    print(name, samples[-1])
```

Expected values are 2.4865, 1.5065 and 32.59 J/mol. The snapshot uses seed 42 for simulated annealing. The largest absolute residual is +49.22 J/mol at $x_2=0.4069$.

For the 1-chlorobutane + ethanol series at 278.15 K, [Martínez et al., tables 1–2](https://doi.org/10.1021/je0000874) calculated energies from pressure data using Barker’s method and a Wilson model. Agreement within this series measures internal consistency. Predictive accuracy must be assessed with independent measurements.
