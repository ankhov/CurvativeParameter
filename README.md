# Curvative Parameter

**English** · [Русский](README.ru.md)

**Fit the two-parameter Margules model to binary mixture data, inspect the residuals and compare five optimization methods in your browser.**

[User guide](docs/en/guide.md) · [Setup and testing](docs/en/setup.md) · [Mathematics](docs/methods.md) · [Architecture](docs/architecture.md) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [Citation](CITATION.cff)

![Curvative Parameter — from an isotherm to a Margules fit](docs/media/overview.gif)

## Where does the curve miss?

For 1-chlorobutane (1) and ethanol (2) at 278.15 K, the largest absolute residual occurs at an ethanol mole fraction of **0.4069**. The model gives 1165.22 J/mol against a tabulated 1116.00 J/mol. Switch from the isotherm to the residual plot to inspect this point.

| Compositions | A₁₂ | A₂₁ | RMSE | Largest signed residual by magnitude |
|---:|---:|---:|---:|---:|
| 16 | 2.4865 | 1.5065 | 32.59 J/mol | +49.22 J/mol |

The [source paper](https://doi.org/10.1021/je0000874) derives excess Gibbs energy from pressure data. The numbers above describe the fit to this series. Independent validation requires separate observations.

## Run locally

```sh
git clone https://github.com/ankhov/CurvativeParameter.git
cd CurvativeParameter
docker compose up --build
```

Open [Quick fit](http://localhost:8000/quick-fit/) to reproduce the example without an account. Select **Explore** to vary either coefficient and compare the trial curve with the fit. Use **Reset parameters** to restore the baseline.

| Task | Where to start |
|---|---|
| Fit your own energy data | Paste two columns or import CSV. Specify x₁ or x₂ in the header. |
| Fit total pressure | Enter both pure-component saturation pressures at the same temperature. |
| Compare optimizers | Sign in, create a dataset and run the five-method comparison. Inspect convergence, error and runtime together. |
| Prepare a report | Export a plot as SVG or PNG, download the CSV or generate a DOCX report for a saved result. |

![Browser, Django, numerical core, reference data, reports and storage](docs/media/architecture.png)

Developed by **Удалой Никита Алексеевич** · [GitHub](https://github.com/ankhov) · [Project updates](https://t.me/ankhovv)
