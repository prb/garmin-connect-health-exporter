from datetime import date

from hypothesis import given
from hypothesis import strategies as st

from garmin_exporter.markdown import YearFile, merge, parse_rows, render

cell = st.text(
    alphabet=st.characters(categories=("Nd", "Lu", "Ll"), max_codepoint=127),
    min_size=1,
    max_size=6,
)
rows_strategy = st.dictionaries(
    st.integers(1, 28).map(lambda d: date(2026, 12, d)),
    st.tuples(cell, cell),
    max_size=10,
)


def year_file(rows: dict[date, tuple[str, ...]]) -> YearFile:
    return YearFile("Sleep", 2026, ("A", "B"), rows)


@given(rows_strategy)
def test_render_parse_round_trip(rows: dict[date, tuple[str, ...]]) -> None:
    assert parse_rows(render(year_file(rows))) == rows


@given(rows_strategy)
def test_render_is_sorted_by_date(rows: dict[date, tuple[str, ...]]) -> None:
    lines = render(year_file(rows)).splitlines()
    body = [line.split("|")[1].strip() for line in lines if line.startswith("| 20")]
    assert body == sorted(d.isoformat() for d in rows)


@given(rows_strategy, rows_strategy)
def test_merge_new_wins_and_keeps_old(
    old: dict[date, tuple[str, ...]], new: dict[date, tuple[str, ...]]
) -> None:
    merged = merge(old, new)
    assert set(merged) == set(old) | set(new)
    assert all(merged[d] == r for d, r in new.items())
    assert all(merged[d] == old[d] for d in old.keys() - new.keys())


def test_render_layout() -> None:
    text = render(year_file({date(2026, 12, 2): ("7.50", "81")}))
    assert text.startswith("---\nmetric: Sleep\nyear: 2026\n")
    assert "# 2026 Sleep" in text
    assert "| 2026-12-02 | 7.50 | 81 |" in text


def test_pipe_in_value_is_escaped() -> None:
    assert "a/b" in render(year_file({date(2026, 12, 1): ("a|b", "1")}))
