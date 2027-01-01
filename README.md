# garmin-exporter

Exports Garmin Connect health metrics to one Markdown file per metric per year,
for example `data/export/2026 Resting Heart Rate.md`.

It uses Garmin's official [Personal API](https://developer.garmin.com/gc-developer-program/personal/personal-api)
and the [official Python client](https://github.com/garmin/connect-personal-api-python).

## Setup

1. Create a Personal API key in [Garmin Connect](https://connect.garmin.com/app/settings/personalApiToken).
2. Save the key in `data/personal-api-key.secret` with `chmod 600`, or set
   `GARMIN_PERSONAL_API_KEY` in the environment.
3. Export:

```sh
uv run garmin-exporter export --days 14
uv run garmin-exporter export --metric sleep --metric steps
```

The exporter exchanges the key for a short-lived bearer token and caches it in
`data/personal-api-token.json`. It never stores your Garmin password. Keys expire
on the schedule chosen when they were created; create a new one when needed.

Metrics: resting-heart-rate, heart-rate-range, steps, sleep, sleep-stages, hrv,
respiration, body-battery, stress, weight, intensity-minutes, fitness-age,
vo2-max.

Re-running updates rows in place and leaves unchanged files alone. Days with no
data are skipped. `data/` is gitignored and holds your key, token cache and
health data.

## Development

```sh
uv sync --extra dev
uv run --extra dev pytest
uv run --extra dev ruff check
uv run --extra dev mypy
```

Keep API keys, tokens, exports and other real data in `data/` or `scratch/`;
both are gitignored. Do not commit personal health data or credentials.

## License

MIT. See [LICENSE](LICENSE).
