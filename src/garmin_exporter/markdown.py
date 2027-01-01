"""Render and parse a year file: YAML front matter plus one Markdown table."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

type Row = tuple[str, ...]
type Rows = dict[date, Row]

_ROW = re.compile(r"^\|\s*(\d{4}-\d{2}-\d{2})\s*\|(.*)\|\s*$")


@dataclass(frozen=True, slots=True)
class YearFile:
    """The content of one metric-year file."""

    metric: str
    year: int
    columns: tuple[str, ...]
    rows: Rows

    @property
    def stem(self) -> str:
        return f"{self.year:04d} {self.metric}"


def _cell(value: str) -> str:
    """Make a value safe for a table cell."""
    return value.replace("|", "/").replace("\n", " ").strip()


def render(year_file: YearFile) -> str:
    """Render a year file as Markdown."""
    header = ("Date", *year_file.columns)
    lines = [
        "---",
        f"metric: {year_file.metric}",
        f"year: {year_file.year:04d}",
        "source: Garmin Connect",
        "---",
        f"# {year_file.stem}",
        "",
        "| " + " | ".join(header) + " |",
        "| " + " | ".join("---" for _ in header) + " |",
    ]
    for day in sorted(year_file.rows):
        cells = (day.isoformat(), *(_cell(v) for v in year_file.rows[day]))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def parse_rows(text: str) -> Rows:
    """Extract the dated table rows from a rendered year file."""
    rows: Rows = {}
    for line in text.splitlines():
        match = _ROW.match(line)
        if match is None:
            continue
        cells = tuple(cell.strip() for cell in match.group(2).split("|"))
        rows[date.fromisoformat(match.group(1))] = cells
    return rows


def merge(existing: Rows, new: Rows) -> Rows:
    """Overlay new rows on existing ones. New values win for the same date."""
    return {**existing, **new}
