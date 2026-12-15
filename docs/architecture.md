# Application architecture

**English** · [Русский](ru/architecture.md)

![Component diagram](media/architecture.png)

## Follow a calculation

1. [Django routes](../main/urls.py) dispatch the request. Server-rendered templates provide the controls. Browser modules preview data and render Plotly figures.
2. [Forms](../main/forms.py) parse columns, normalize mole fractions to x₂, convert units and validate input. Server validation also runs on requests made without JavaScript.
3. [Views](../main/views.py) resolve the selected data and call [thermo.py](../main/thermo.py). The numerical module depends on NumPy and the Python standard library.
4. Quick fit renders the result without creating a history record. Authenticated workflows use [models](../main/models.py) and SQLite for datasets and saved runs. [Projects](../main/projects.py) group records.
5. Browser code handles chart exports. [Report generation](../main/report.py) prepares documents from saved data.

## Deployment

[Local Docker Compose](../docker-compose.yml) exposes the application on loopback. The [HTTPS stand](../compose.stand.yml) terminates TLS at Nginx and connects to Gunicorn over a Unix socket. Keep database files, TLS keys and environment variables outside release archives.

The landing page reads a precomputed example. After changing the solver or reference series, run `python -m main.home_example` and compare the result with Quick fit.
