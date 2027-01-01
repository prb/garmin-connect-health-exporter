from datetime import date
from typing import Any

import pytest
from garmin_personal_api import HttpError

from garmin_exporter.client import OfficialApi


class FakePersonalClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, date, date]] = []

    def get_daily_summaries(self, start_date: date, end_date: date) -> Any:
        self.calls.append(("daily_summaries", start_date, end_date))
        return {"data": []}

    def get_daily_sleep_summaries(self, start_date: date, end_date: date) -> Any:
        self.calls.append(("sleep_summaries", start_date, end_date))
        return []

    def get_daily_hrv_summaries(self, start_date: date, end_date: date) -> Any:
        self.calls.append(("hrv_summaries", start_date, end_date))
        return {"hrvSummaries": []}

    def get_weight_measurements(self, start_date: date, end_date: date) -> Any:
        self.calls.append(("weight", start_date, end_date))
        return {"dailyWeightSummaries": []}

    def get_daily_vo2_max(self, start_date: date, end_date: date) -> Any:
        self.calls.append(("vo2_max", start_date, end_date))
        return []

    def get_fitness_age(self, calendar_date: date) -> Any:
        self.calls.append(("fitness_age", calendar_date, calendar_date))
        return {}


def test_range_payloads_are_cached() -> None:
    client = FakePersonalClient()
    api = OfficialApi(client)
    start = date(2026, 12, 1)
    end = date(2026, 12, 31)

    api.daily_summaries(start, end)
    api.daily_summaries(start, end)

    assert client.calls == [("daily_summaries", start, end)]


def test_fitness_age_is_cached_per_day() -> None:
    client = FakePersonalClient()
    api = OfficialApi(client)
    day = date(2026, 12, 1)

    api.fitness_age(day)
    api.fitness_age(day)

    assert client.calls == [("fitness_age", day, day)]


class RateLimitedClient(FakePersonalClient):
    def __init__(self) -> None:
        super().__init__()
        self.limited = True

    def get_daily_summaries(self, start_date: date, end_date: date) -> Any:
        if self.limited:
            self.limited = False
            raise HttpError(
                status_code=429,
                method="GET",
                url="https://example.invalid",
                response_text='{"retryInSeconds": 0}',
            )
        return super().get_daily_summaries(start_date, end_date)


def test_rate_limited_requests_are_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(
        "garmin_exporter.client.time.sleep", lambda seconds: sleeps.append(seconds)
    )
    api = OfficialApi(RateLimitedClient())
    day = date(2026, 12, 1)

    assert api.daily_summaries(day, day) == {"data": []}
    assert sleeps == [1.0]
