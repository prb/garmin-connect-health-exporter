from datetime import date, timedelta
from pathlib import Path
from typing import Any

from garmin_exporter.exporter import date_range, export
from garmin_exporter.metrics import METRICS_BY_KEY


def days_between(start: date, end: date) -> list[date]:
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


class FakeApi:
    def __init__(self, rhr: int = 52) -> None:
        self.rhr = rhr
        self.fitness_age_calls: list[date] = []

    def daily_summaries(self, start: date, end: date) -> dict[str, Any]:
        data = []
        for day in days_between(start, end):
            if day == date(2026, 12, 3):
                continue
            data.append(
                {
                    "calendarDate": day.isoformat(),
                    "movement": {"steps": {"value": 9000}},
                    "heartRate": {
                        "restingValue": self.rhr,
                        "minValue": 45,
                        "maxValue": 160,
                    },
                    "intensityMinutes": {"moderate": 20, "vigorous": 15},
                    "respiration": {"avgValue": 14, "minValue": 11, "maxValue": 18},
                    "bodyBattery": {"minValue": 15, "maxValue": 90},
                    "stress": {"avgLevel": 27},
                }
            )
        return {"data": data}

    def sleep_summaries(self, start: date, end: date) -> list[dict[str, Any]]:
        return [
            {
                "calendarDate": day.isoformat(),
                "sleepTimeSeconds": 27000,
                "sleepScores": {"overall": {"value": 81}},
                "deepSleepSeconds": 3600,
                "lightSleepSeconds": 7200,
                "remSleepSeconds": 5400,
                "awakeSleepSeconds": 1800,
            }
            for day in days_between(start, end)
            if day != date(2026, 12, 3)
        ]

    def hrv_summaries(self, start: date, end: date) -> dict[str, Any]:
        return {
            "hrvSummaries": [
                {"calendarDate": day.isoformat(), "lastNightAvg": 55}
                for day in days_between(start, end)
                if day != date(2026, 12, 3)
            ]
        }

    def weight_measurements(self, start: date, end: date) -> dict[str, Any]:
        return {
            "dailyWeightSummaries": [
                {
                    "summaryDate": day.isoformat(),
                    "latestWeight": {"weight": 70500},
                }
                for day in days_between(start, end)
                if day != date(2026, 12, 3)
            ]
        }

    def daily_vo2_max(self, start: date, end: date) -> list[dict[str, Any]]:
        return [
            {
                "generic": {
                    "calendarDate": day.isoformat(),
                    "vo2MaxPreciseValue": 48.5,
                },
                "cycling": None,
            }
            for day in days_between(start, end)
            if day != date(2026, 12, 3)
        ]

    def fitness_age(self, day: date) -> dict[str, Any]:
        self.fitness_age_calls.append(day)
        if day == date(2026, 12, 3):
            return {}
        return {
            "fitnessAge": 40.5,
            "previousFitnessAge": 41.0,
            "chronologicalAge": 45,
            "components": {
                "bodyFat": {"value": 20.0},
                "rhr": {"value": 50},
            },
        }


DAYS = [date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)]


def test_date_range() -> None:
    assert date_range(date(2026, 12, 3), 3) == DAYS


def test_export_writes_year_files(tmp_path: Path) -> None:
    export(FakeApi(), tmp_path, DAYS)

    rhr = (tmp_path / "2026 Resting Heart Rate.md").read_text()
    assert "| 2026-12-01 | 52 |" in rhr
    assert "2026-12-03" not in rhr  # no data that day
    hr_range = (tmp_path / "2026 Heart Rate Range.md").read_text()
    assert "| 2026-12-01 | 45 | 160 |" in hr_range
    assert "| 2026-12-01 | 9000 |" in (tmp_path / "2026 Steps.md").read_text()
    assert "| 2026-12-02 | 7.50 | 81 |" in (tmp_path / "2026 Sleep.md").read_text()
    stages = (tmp_path / "2026 Sleep Stages.md").read_text()
    assert "| 2026-12-01 | 1.00 | 2.00 | 1.50 | 0.50 |" in stages
    assert "| 2026-12-01 | 55 |" in (tmp_path / "2026 HRV.md").read_text()
    resp = (tmp_path / "2026 Respiration.md").read_text()
    assert "| 2026-12-01 | 14 | 11 | 18 |" in resp
    battery = (tmp_path / "2026 Body Battery.md").read_text()
    assert "| 2026-12-01 | 90 | 15 |" in battery
    assert "| 2026-12-01 | 27 |" in (tmp_path / "2026 Stress.md").read_text()
    assert "| 2026-12-01 | 70.5 |" in (tmp_path / "2026 Weight.md").read_text()
    intensity = (tmp_path / "2026 Intensity Minutes.md").read_text()
    assert "| 2026-12-01 | 20 | 15 | 35 |" in intensity
    fitness_age = (tmp_path / "2026 Fitness Age.md").read_text()
    assert "| 2026-12-01 | 40.5 | 41.0 | 45 | 20.0 | 50 |" in fitness_age
    assert "| 2026-12-01 | 48.5 |  |" in (tmp_path / "2026 VO2 Max.md").read_text()


def test_export_is_idempotent_and_updates(tmp_path: Path) -> None:
    export(FakeApi(), tmp_path, DAYS)
    assert export(FakeApi(), tmp_path, DAYS) == []

    changed = export(FakeApi(rhr=55), tmp_path, DAYS[:1])

    assert [path.name for path in changed] == ["2026 Resting Heart Rate.md"]
    text = changed[0].read_text()
    assert "| 2026-12-01 | 55 |" in text
    assert "| 2026-12-02 | 52 |" in text  # untouched days are kept


def test_years_split_into_files(tmp_path: Path) -> None:
    days = [date(2025, 12, 31), date(2026, 1, 1)]

    export(FakeApi(), tmp_path, days, [METRICS_BY_KEY["steps"]])

    assert (tmp_path / "2025 Steps.md").exists()
    assert (tmp_path / "2026 Steps.md").exists()


def test_fitness_age_is_fetched_per_day(tmp_path: Path) -> None:
    api = FakeApi()

    export(api, tmp_path, DAYS, [METRICS_BY_KEY["fitness-age"]])

    assert api.fitness_age_calls == DAYS
    assert (tmp_path / "2026 Fitness Age.md").exists()
