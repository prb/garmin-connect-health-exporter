"""Fetch metrics for a date range and store them."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path

from .markdown import Row
from .metrics import METRICS, GarminApi, Metric
from .store import update_metric

log = logging.getLogger(__name__)


def date_range(end: date, days: int) -> list[date]:
    """The `days` dates ending at `end`, oldest first."""
    return [end - timedelta(days=offset) for offset in range(days - 1, -1, -1)]


def export(
    api: GarminApi,
    export_dir: Path,
    days: Iterable[date],
    metrics: Iterable[Metric] = METRICS,
) -> list[Path]:
    """Export the metrics for each day. Returns the files that changed."""
    chosen = tuple(metrics)
    day_list = tuple(days)
    if not day_list:
        return []
    requested = set(day_list)
    rows: dict[str, dict[date, Row]] = {metric.name: {} for metric in chosen}

    for metric in chosen:
        try:
            fetched = metric.fetch_range(api, min(requested), max(requested))
        except Exception:  # one metric must not stop the others
            log.exception("Failed %s for the requested range", metric.name)
            continue
        rows[metric.name] = {
            day: row for day, row in fetched.items() if day in requested
        }

    changed: list[Path] = []
    for metric in chosen:
        changed.extend(update_metric(export_dir, metric, rows[metric.name]))
    return changed
