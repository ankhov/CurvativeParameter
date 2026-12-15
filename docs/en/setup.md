# Setup and testing

**English** · [Русский](../ru/setup.md) · [Overview](../../README.md) · [User guide](guide.md)

## Local setup

Clone the repository and enter the project directory.

```sh
git clone https://github.com/ankhov/CurvativeParameter.git
cd CurvativeParameter
```

With Docker Compose, run `docker compose up --build`. Alternatively, use Python 3.12 and create a virtual environment with `python -m venv .venv`.

| Shell | Activation |
|---|---|
| --- | --- |
| PowerShell (Windows) | `.\.venv\Scripts\Activate.ps1` |

Install dependencies, apply migrations and start Django.

```sh
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open [localhost:8000](http://localhost:8000/). The reference library and [first fit](guide.md#your-first-fit) work without registration.

## Local HTTPS

Set `DJANGO_SECRET_KEY` and point `STAND_TLS_DIR` to an absolute directory containing `cert.pem` and `key.pem` for localhost. Run `docker compose -f compose.stand.yml up --build` to start the [HTTPS instance](https://localhost:8443/) with a separate SQLite volume.

In [compose.stand.yml](../../compose.stand.yml), only the gateway receives the certificate and publishes a port (`STAND_PORT`, default 8443). It forwards requests to the web service over a shared Unix socket. Use `STAND_SOCKET=1` only with a private socket and trusted gateway. Start both services after changes and recreate the gateway after editing Nginx configuration. Local Django runserver runs independently.

### Diagnose failures

If the web service stops, the gateway serves [its own error page](../../gateway/error.html) with HTTP 502 or JSON with the same status for API requests. Gateway, TLS and network failures can prevent any HTTP response. The gateway read timeout is 55 seconds and the browser API timeout is 60 seconds.

After migrations, Docker checks the public reference response from `/api/search/` over the socket every 30 seconds. Inspect service health and summarize the last hour from the repository root.

```sh
docker compose -f compose.stand.yml ps
docker compose -f compose.stand.yml logs --no-color --no-log-prefix --since 1h gateway | python tools/stand_metrics.py
```

The summary includes request counts, 4xx and 5xx responses, mean and maximum duration in milliseconds. Gateway access logs contain status and duration only. Detailed request errors are disabled to avoid recording query strings. Nginx startup messages remain in container logs. Health checks bypass the gateway counters.

## Repository map

| Path | Contents |
|---|---|
| [Numerical core](../../main/thermo.py) | Margules model, optimization, metrics and pressure calculations usable independently of Django |
| [Application](../../main/) | Models, forms, views, templates and migrations |
| [Configuration](../../website/) and [assets](../../static/) | Settings, routes, styles, scripts and local Plotly build |
| [Measurements](../extracted_data/) and [reference data](../../main/data/) | Extracted series and prepared reference tables |
| [Tools](../../tools/) and [tests](../../main/tests/) | Reproduction scripts, SQLite copying and automated tests |

## Verification and reproduction

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test main
```

With Google Chrome and the Python package `playwright`, run `python manage.py test main.tests.browser`. The suite uses a temporary Django database and covers widths of 320, 390 and 1320 pixels, keyboard navigation, 404s, lost responses, sign-in recovery, filters, convergence warnings and CSV export when Plotly fails.

- `python tools/refit_reference.py` regenerates two files in `main/data/` from 842 points across 59 isotherms. Review the resulting diff.
- `python tools/martinez_crosscheck.py` reports energy and pressure fits for 1-chlorobutane and ethanol at 278.15 K. See [numerical methods](../methods.md) and [technical notes in Russian](../model.md).

## Quick fit analytics

Collection defaults to off. After migrations set `FIT_ANALYTICS=1`, restart Django and run `python manage.py fit_funnel`. For each scenario the report covers the full retention period and shows the success rate, median time to first result and fractions of successful journeys that started a transfer or saved a dataset.

The `main_fitevent` table stores event type (open, success, failure, export, transfer, save), scenario (own or example), time and random journey and action IDs. It excludes usernames, account IDs, IP addresses, filenames, measurements and mixture names. Configure web server logs separately.

Each browser session counts one journey per scenario. Opening the prepared example immediately records success. Editing continues that journey. New attempts and corrections receive a signed action ID valid for one day. Refreshes and retries of the same submission do not increment that event. Export and transfer count once per issued result. Saving counts after the dataset is written.

### Compare campaigns

With analytics enabled, open these links in separate browser profiles to test independent visits.

- [Telegram chat](http://localhost:8000/quick-fit/?new=1&utm_source=telegram&utm_medium=chat&utm_campaign=demo)
- [Presentation QR code](http://localhost:8000/quick-fit/?new=1&utm_source=presentation&utm_medium=qr&utm_campaign=demo)

After migration 0027, `python manage.py fit_funnel --by-utm` groups journeys by campaign, source and medium. Open counts form visits. The first visit per scenario and session determines attribution through registration and saving.

Django setting `FIT_UTM_LINKS` lists allowed triples. Unknown, incomplete or duplicate parameters are omitted. These visits and pre-migration opens appear in the untagged group. Replace localhost with the deployed origin before sharing links.

## Public origin

The planned domain is `https://curvativeparameter.ru`. Set `PUBLIC_ORIGIN` for canonical URLs, Open Graph, robots.txt and sitemap.xml. The sitemap lists the home page, Quick fit and the reference library. Metadata and sitemap URLs exclude search parameters, isotherm selections and user data. Domain registration, DNS and TLS provisioning are separate deployment steps.
