"""Write per-metric, per-year Markdown files, updating them in place."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from pathlib import Path

from .markdown import Row, Rows, YearFile, merge, parse_rows, render
from .metrics import Metric


def update_metric(
    export_dir: Path, metric: Metric, new_rows: dict[date, Row]
) -> list[Path]:
    """Merge new rows into the metric's year files.

    Returns the paths of files that were created or changed. Files whose
    content would not change are left untouched.
    """
    by_year: dict[int, Rows] = defaultdict(dict)
    for day, row in new_rows.items():
        by_year[day.year][day] = row

    export_dir.mkdir(parents=True, exist_ok=True)
    changed: list[Path] = []
    for year, rows in sorted(by_year.items()):
        year_file = YearFile(metric.name, year, metric.columns, {})
        path = export_dir / f"{year_file.stem}.md"
        existing = parse_rows(path.read_text("utf-8")) if path.exists() else {}
        merged = merge(existing, rows)
        text = render(YearFile(metric.name, year, metric.columns, merged))
        if path.exists() and path.read_text("utf-8") == text:
            continue
        path.write_text(text, "utf-8")
        changed.append(path)
    return changed
