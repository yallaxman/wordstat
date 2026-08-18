from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass
from typing import Any, Self

import aiohttp

WORDSTAT_TOP_URL = "https://searchapi.api.cloud.yandex.net/v2/wordstat/topRequests"


class WordstatError(RuntimeError):
    """A user-safe Wordstat API error."""


@dataclass(frozen=True, slots=True)
class WordstatItem:
    phrase: str
    count: int


@dataclass(frozen=True, slots=True)
class TopRequestsResponse:
    total_count: int
    results: tuple[WordstatItem, ...]
    associations: tuple[WordstatItem, ...]


class AsyncRateLimiter:
    def __init__(self, requests_per_second: float) -> None:
        self._interval = 1 / requests_per_second
        self._lock = asyncio.Lock()
        self._next_request_at = 0.0

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            delay = self._next_request_at - now
            if delay > 0:
                await asyncio.sleep(delay)
            self._next_request_at = time.monotonic() + self._interval


class WordstatClient:
    def __init__(
        self,
        api_key: str,
        folder_id: str,
        *,
        requests_per_second: float = 5,
        max_retries: int = 4,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        self._api_key = api_key
        self._folder_id = folder_id
        self._max_retries = max_retries
        self._session = session
        self._owns_session = session is None
        self._rate_limiter = AsyncRateLimiter(requests_per_second)

    async def __aenter__(self) -> Self:
        if self._session is None:
            timeout = aiohttp.ClientTimeout(total=75, connect=10, sock_read=60)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._owns_session and self._session is not None:
            await self._session.close()
            self._session = None

    async def get_top_requests(
        self,
        phrase: str,
        *,
        num_phrases: int,
        regions: tuple[str, ...],
    ) -> TopRequestsResponse:
        if self._session is None:
            raise RuntimeError("WordstatClient должен использоваться внутри async with")

        payload = {
            "phrase": phrase,
            "numPhrases": num_phrases,
            "regions": list(regions),
            "devices": ["DEVICE_ALL"],
            "folderId": self._folder_id,
        }
        headers = {
            "Authorization": f"Api-key {self._api_key}",
            "Content-Type": "application/json",
        }
        last_error = "Неизвестная ошибка Wordstat"

        for attempt in range(self._max_retries + 1):
            await self._rate_limiter.wait()
            try:
                async with self._session.post(
                    WORDSTAT_TOP_URL,
                    json=payload,
                    headers=headers,
                ) as response:
                    if response.status == 200:
                        try:
                            data = await response.json()
                        except (aiohttp.ContentTypeError, ValueError) as exc:
                            raise WordstatError(
                                "Wordstat вернул некорректный JSON"
                            ) from exc
                        return _parse_response(data)

                    response_text = (await response.text())[:500]
                    last_error = _http_error_message(response.status, response_text)
                    if response.status not in {429, 500, 502, 503, 504}:
                        raise WordstatError(last_error)

                    if attempt < self._max_retries:
                        await asyncio.sleep(_retry_delay(response, attempt))
            except WordstatError:
                raise
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                last_error = f"Сетевая ошибка Wordstat: {type(exc).__name__}"
                if attempt < self._max_retries:
                    await asyncio.sleep(_backoff(attempt))
                    continue

        raise WordstatError(last_error)


def _parse_response(data: Any) -> TopRequestsResponse:
    if not isinstance(data, dict):
        raise WordstatError("Wordstat вернул ответ неизвестного формата")
    return TopRequestsResponse(
        total_count=_as_int(data.get("totalCount", 0)),
        results=_parse_items(data.get("results", [])),
        associations=_parse_items(data.get("associations", [])),
    )


def _parse_items(value: Any) -> tuple[WordstatItem, ...]:
    if not isinstance(value, list):
        return ()
    items: list[WordstatItem] = []
    for raw in value:
        if not isinstance(raw, dict):
            continue
        phrase = str(raw.get("phrase", "")).strip()
        if phrase:
            items.append(
                WordstatItem(phrase=phrase, count=_as_int(raw.get("count", 0)))
            )
    return tuple(items)


def _as_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _http_error_message(status: int, body: str) -> str:
    suffix = f": {body}" if body else ""
    if status == 400:
        return f"Wordstat отклонил параметры запроса (400){suffix}"
    if status == 401:
        return "Wordstat отклонил API-ключ (401). Проверьте YANDEX_API_KEY."
    if status == 403:
        return (
            "Нет доступа к Wordstat (403). Проверьте роль "
            "search-api.webSearch.user, scope ключа и folderId."
        )
    if status == 429:
        return "Превышена квота Wordstat (429)"
    return f"Wordstat временно недоступен, HTTP {status}{suffix}"


def _retry_delay(response: aiohttp.ClientResponse, attempt: int) -> float:
    retry_after = response.headers.get("Retry-After")
    if retry_after:
        try:
            return min(float(retry_after), 60.0)
        except ValueError:
            pass
    return _backoff(attempt)


def _backoff(attempt: int) -> float:
    return min(2**attempt + random.uniform(0, 0.5), 30.0)
