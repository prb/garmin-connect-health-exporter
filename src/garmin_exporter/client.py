"""Authenticate with Garmin's Personal API and cache endpoint responses."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from garmin_personal_api import (
    GarminPersonalApiClient,
    HttpError,
    PersonalApiAuthenticator,
)

from .metrics import GarminApi


class AuthError(RuntimeError):
    """Raised when no API key is available or token exchange fails."""


class PersonalApiClient(Protocol):
    """The subset of Garmin's client used by the exporter."""

    def get_daily_summaries(self, start_date: date, end_date: date) -> Any: ...
    def get_daily_sleep_summaries(self, start_date: date, end_date: date) -> Any: ...
    def get_daily_hrv_summaries(self, start_date: date, end_date: date) -> Any: ...
    def get_weight_measurements(self, start_date: date, end_date: date) -> Any: ...
    def get_daily_vo2_max(self, start_date: date, end_date: date) -> Any: ...
    def get_fitness_age(self, calendar_date: date) -> Any: ...


class OfficialApi:
    """Cache each endpoint response for the duration of one export."""

    def __init__(self, client: PersonalApiClient) -> None:
        self._client = client
        self._cache: dict[tuple[str, date, date], Any] = {}

    @staticmethod
    def _retry_delay(response_text: str) -> float:
        try:
            payload = json.loads(response_text)
        except TypeError, ValueError:
            payload = {}
        seconds = payload.get("retryInSeconds") if isinstance(payload, dict) else None
        if isinstance(seconds, bool) or not isinstance(seconds, int | float):
            return 31.0
        return min(max(float(seconds) + 1, 1.0), 120.0)

    def _request(self, fetch: Callable[[], Any]) -> Any:
        for attempt in range(5):
            try:
                return fetch()
            except HttpError as error:
                if error.status_code != 429 or attempt == 4:
                    raise
                time.sleep(self._retry_delay(error.response_text))
        raise AssertionError("unreachable")

    def _range(
        self,
        key: str,
        start: date,
        end: date,
        fetch: Callable[[date, date], Any],
    ) -> Any:
        cache_key = (key, start, end)
        if cache_key not in self._cache:
            self._cache[cache_key] = self._request(lambda: fetch(start, end))
        return self._cache[cache_key]

    def daily_summaries(self, start: date, end: date) -> Any:
        return self._range(
            "daily_summaries", start, end, self._client.get_daily_summaries
        )

    def sleep_summaries(self, start: date, end: date) -> Any:
        return self._range(
            "sleep_summaries", start, end, self._client.get_daily_sleep_summaries
        )

    def hrv_summaries(self, start: date, end: date) -> Any:
        return self._range(
            "hrv_summaries", start, end, self._client.get_daily_hrv_summaries
        )

    def weight_measurements(self, start: date, end: date) -> Any:
        return self._range(
            "weight_measurements", start, end, self._client.get_weight_measurements
        )

    def daily_vo2_max(self, start: date, end: date) -> Any:
        return self._range("vo2_max", start, end, self._client.get_daily_vo2_max)

    def fitness_age(self, day: date) -> Any:
        return self._range(
            "fitness_age",
            day,
            day,
            lambda start, _end: self._client.get_fitness_age(start),
        )


def _read_api_key(path: Path) -> str:
    if path.is_file():
        key = path.read_text("utf-8").strip()
        if key:
            return key
    env_key = os.environ.get("GARMIN_PERSONAL_API_KEY", "").strip()
    if env_key:
        return env_key
    raise AuthError(
        f"No Garmin API key found. Put it in {path} or set GARMIN_PERSONAL_API_KEY."
    )


@contextmanager
def connect(api_key_file: Path, token_cache_file: Path) -> Iterator[GarminApi]:
    """Exchange the Personal API key for a token and yield a cached client."""
    key = _read_api_key(api_key_file)
    token_cache_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        with PersonalApiAuthenticator(
            bearer_token_cache_file=token_cache_file
        ) as authenticator:
            token = authenticator.obtain_token(key)
    except Exception as error:
        raise AuthError("Could not obtain a Garmin Personal API token.") from error

    with GarminPersonalApiClient(token.access_token) as client:
        yield OfficialApi(client)
