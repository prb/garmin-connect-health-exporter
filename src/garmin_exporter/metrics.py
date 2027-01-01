"""Metric definitions: what to fetch from Garmin Connect and how to tabulate it."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Protocol

from .markdown import Row

type Payload = dict[str, Any]
type Entries = list[Payload]

log = logging.getLogger(__name__)


class GarminApi(Protocol):
    """The Personal API endpoints used by the exporter."""

    def daily_summaries(self, start: date, end: date) -> Any: ...
    def sleep_summaries(self, start: date, end: date) -> Any: ...
    def hrv_summaries(self, start: date, end: date) -> Any: ...
    def weight_measurements(self, start: date, end: date) -> Any: ...
    def daily_vo2_max(self, start: date, end: date) -> Any: ...
    def fitness_age(self, day: date) -> Any: ...


type RangeFetcher = Callable[[GarminApi, date, date], dict[date, Row]]


@dataclass(frozen=True, slots=True)
class Metric:
    """One exported metric, stored as one file per year."""

    name: str
    columns: tuple[str, ...]
    fetch_range: RangeFetcher


def _num(
    value: Any,
    digits: int = 0,
    *,
    allow_zero: bool = False,
) -> str | None:
    """Format a number, or None when it is missing or not a valid reading."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if value < 0 or (value == 0 and not allow_zero):
        return None
    return f"{value:.{digits}f}"


def _hours(value: Any, *, allow_zero: bool = False) -> str | None:
    """Convert seconds to hours, or None when the value is not numeric."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return _num(value / 3600, 2, allow_zero=allow_zero)


def _all(*values: str | None) -> Row | None:
    """Return the values if every one is present, else None."""
    if any(value is None for value in values):
        return None
    return tuple(value for value in values if value is not None)


def _row_if_any(*values: str | None) -> Row | None:
    """Return a row with blank optional cells, or None when all are missing."""
    if all(value is None for value in values):
        return None
    return tuple(value if value is not None else "" for value in values)


def _as_dict(value: Any) -> Payload:
    return value if isinstance(value, dict) else {}


def _as_entries(value: Any) -> Entries:
    if not isinstance(value, list):
        return []
    return [entry for entry in value if isinstance(entry, dict)]


def _field(entry: Payload, key: str) -> Payload:
    return _as_dict(entry.get(key))


def _entry_day(entry: Payload, key: str = "calendarDate") -> date | None:
    value = entry.get(key)
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _dated(
    entry: Payload, extract: Callable[[Payload], Row | None]
) -> tuple[date, Row] | None:
    day = _entry_day(entry)
    if day is None:
        return None
    row = extract(entry)
    return (day, row) if row is not None else None


def _rows(
    entries: Entries,
    extract: Callable[[Payload], tuple[date, Row] | None],
) -> dict[date, Row]:
    rows: dict[date, Row] = {}
    for entry in entries:
        parsed = extract(entry)
        if parsed is not None:
            day, row = parsed
            rows[day] = row
    return rows


def _fetch_entries(
    metric_name: str,
    start: date,
    end: date,
    chunk_days: int,
    fetch: Callable[[date, date], Any],
) -> Entries:
    """Fetch a date range in chunks, keeping successful chunks on failure."""
    entries: Entries = []
    chunk_start = start
    while chunk_start <= end:
        chunk_end = min(end, chunk_start + timedelta(days=chunk_days - 1))
        try:
            entries.extend(_as_entries(fetch(chunk_start, chunk_end)))
        except Exception:  # one failed chunk must not lose the rest
            log.exception("Failed %s for %s to %s", metric_name, chunk_start, chunk_end)
        chunk_start = chunk_end + timedelta(days=1)
    return entries


def _daily_summary_entries(api: GarminApi, start: date, end: date) -> Entries:
    return _fetch_entries(
        "Daily summaries",
        start,
        end,
        90,
        lambda chunk_start, chunk_end: _as_dict(
            api.daily_summaries(chunk_start, chunk_end)
        ).get("data"),
    )


def _summary_rows(
    api: GarminApi,
    start: date,
    end: date,
    extract: Callable[[Payload], Row | None],
) -> dict[date, Row]:
    return _rows(
        _daily_summary_entries(api, start, end),
        lambda entry: _dated(entry, extract),
    )


def _resting_hr(api: GarminApi, start: date, end: date) -> dict[date, Row]:
    return _summary_rows(
        api,
        start,
        end,
        lambda entry: _all(_num(_field(entry, "heartRate").get("restingValue"))),
    )


def _heart_rate_range(api: GarminApi, start: date, end: date) -> dict[date, Row]:
    return _summary_rows(
        api,
        start,
        end,
        lambda entry: _row_if_any(
            _num(_field(entry, "heartRate").get("minValue")),
            _num(_field(entry, "heartRate").get("maxValue")),
        ),
    )


def _steps(api: GarminApi, start: date, end: date) -> dict[date, Row]:
    def extract(entry: Payload) -> Row | None:
        steps = _field(_field(entry, "movement"), "steps")
        return _all(_num(steps.get("value")))

    return _summary_rows(api, start, end, extract)


def _respiration(api: GarminApi, start: date, end: date) -> dict[date, Row]:
    def extract(entry: Payload) -> Row | None:
        respiration = _field(entry, "respiration")
        return _row_if_any(
            _num(respiration.get("avgValue")),
            _num(respiration.get("minValue")),
            _num(respiration.get("maxValue")),
        )

    return _summary_rows(api, start, end, extract)


def _body_battery(api: GarminApi, start: date, end: date) -> dict[date, Row]:
    def extract(entry: Payload) -> Row | None:
        battery = _field(entry, "bodyBattery")
        return _all(
            _num(battery.get("maxValue")),
            _num(battery.get("minValue"), allow_zero=True),
        )

    return _summary_rows(api, start, end, extract)


def _stress(api: GarminApi, start: date, end: date) -> dict[date, Row]:
    return _summary_rows(
        api,
        start,
        end,
        lambda entry: _all(_num(_field(entry, "stress").get("avgLevel"))),
    )


def _intensity_minutes(api: GarminApi, start: date, end: date) -> dict[date, Row]:
    def extract(entry: Payload) -> Row | None:
        intensity = _field(entry, "intensityMinutes")
        moderate = intensity.get("moderate")
        vigorous = intensity.get("vigorous")
        total = (
            moderate + vigorous
            if isinstance(moderate, int | float)
            and not isinstance(moderate, bool)
            and isinstance(vigorous, int | float)
            and not isinstance(vigorous, bool)
            else None
        )
        return _row_if_any(
            _num(moderate, allow_zero=True),
            _num(vigorous, allow_zero=True),
            _num(total, allow_zero=True),
        )

    return _summary_rows(api, start, end, extract)


def _sleep(api: GarminApi, start: date, end: date) -> dict[date, Row]:
    entries = _fetch_entries("Sleep", start, end, 31, api.sleep_summaries)

    def extract(entry: Payload) -> Row | None:
        score = _field(_field(entry, "sleepScores"), "overall").get("value")
        return _all(_hours(entry.get("sleepTimeSeconds")), _num(score))

    return _rows(entries, lambda entry: _dated(entry, extract))


def _sleep_stages(api: GarminApi, start: date, end: date) -> dict[date, Row]:
    entries = _fetch_entries("Sleep Stages", start, end, 31, api.sleep_summaries)

    def extract(entry: Payload) -> Row | None:
        return _row_if_any(
            _hours(entry.get("deepSleepSeconds"), allow_zero=True),
            _hours(entry.get("lightSleepSeconds"), allow_zero=True),
            _hours(entry.get("remSleepSeconds"), allow_zero=True),
            _hours(entry.get("awakeSleepSeconds"), allow_zero=True),
        )

    return _rows(entries, lambda entry: _dated(entry, extract))


def _hrv(api: GarminApi, start: date, end: date) -> dict[date, Row]:
    entries = _fetch_entries(
        "HRV",
        start,
        end,
        365,
        lambda chunk_start, chunk_end: _as_dict(
            api.hrv_summaries(chunk_start, chunk_end)
        ).get("hrvSummaries"),
    )
    return _rows(
        entries,
        lambda entry: _dated(entry, lambda item: _all(_num(item.get("lastNightAvg")))),
    )


def _weight(api: GarminApi, start: date, end: date) -> dict[date, Row]:
    entries = _fetch_entries(
        "Weight",
        start,
        end,
        365,
        lambda chunk_start, chunk_end: _as_dict(
            api.weight_measurements(chunk_start, chunk_end)
        ).get("dailyWeightSummaries"),
    )

    def extract(entry: Payload) -> tuple[date, Row] | None:
        day = _entry_day(entry, "summaryDate")
        grams = _field(entry, "latestWeight").get("weight")
        if day is None or isinstance(grams, bool) or not isinstance(grams, int | float):
            return None
        row = _all(_num(grams / 1000, 1))
        return (day, row) if row is not None else None

    return _rows(entries, extract)


def _fitness_age(api: GarminApi, start: date, end: date) -> dict[date, Row]:
    rows: dict[date, Row] = {}
    day = start
    while day <= end:
        try:
            payload = _as_dict(api.fitness_age(day))
        except Exception:  # one failed day must not stop the rest
            log.exception("Failed Fitness Age for %s", day)
            day += timedelta(days=1)
            continue
        components = _field(payload, "components")
        fitness_age = _num(payload.get("fitnessAge"), 1)
        if fitness_age is not None:
            row = _row_if_any(
                fitness_age,
                _num(payload.get("previousFitnessAge"), 1),
                _num(payload.get("chronologicalAge")),
                _num(_field(components, "bodyFat").get("value"), 1),
                _num(_field(components, "rhr").get("value")),
            )
            if row is not None:
                rows[day] = row
        day += timedelta(days=1)
    return rows


def _vo2_value(entry: Payload) -> Any:
    precise = entry.get("vo2MaxPreciseValue")
    return precise if isinstance(precise, int | float) else entry.get("vo2MaxValue")


def _vo2_max(api: GarminApi, start: date, end: date) -> dict[date, Row]:
    entries = _fetch_entries("VO2 Max", start, end, 365, api.daily_vo2_max)

    def extract(entry: Payload) -> tuple[date, Row] | None:
        running = _field(entry, "generic")
        cycling = _field(entry, "cycling")
        day = _entry_day(running) or _entry_day(cycling)
        if day is None:
            return None
        row = _row_if_any(
            _num(_vo2_value(running), 1),
            _num(_vo2_value(cycling), 1),
        )
        return (day, row) if row is not None else None

    return _rows(entries, extract)


METRICS: tuple[Metric, ...] = (
    Metric("Resting Heart Rate", ("Resting HR (bpm)",), _resting_hr),
    Metric("Heart Rate Range", ("Min (bpm)", "Max (bpm)"), _heart_rate_range),
    Metric("Steps", ("Steps",), _steps),
    Metric("Sleep", ("Duration (h)", "Score"), _sleep),
    Metric(
        "Sleep Stages",
        ("Deep (h)", "Light (h)", "REM (h)", "Awake (h)"),
        _sleep_stages,
    ),
    Metric("HRV", ("Last night avg (ms)",), _hrv),
    Metric(
        "Respiration",
        ("Average (brpm)", "Min (brpm)", "Max (brpm)"),
        _respiration,
    ),
    Metric("Body Battery", ("High", "Low"), _body_battery),
    Metric("Stress", ("Average",), _stress),
    Metric("Weight", ("Weight (kg)",), _weight),
    Metric(
        "Intensity Minutes",
        ("Moderate", "Vigorous", "Total"),
        _intensity_minutes,
    ),
    Metric(
        "Fitness Age",
        (
            "Fitness Age",
            "Previous",
            "Chronological Age",
            "Body Fat (%)",
            "Resting HR (bpm)",
        ),
        _fitness_age,
    ),
    Metric("VO2 Max", ("Running", "Cycling"), _vo2_max),
)

METRICS_BY_KEY: dict[str, Metric] = {
    metric.name.lower().replace(" ", "-"): metric for metric in METRICS
}
