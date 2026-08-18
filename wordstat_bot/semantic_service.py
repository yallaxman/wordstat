from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from .parser import normalize_phrase
from .wordstat_client import TopRequestsResponse, WordstatClient, WordstatError

ProgressCallback = Callable[[int, int], Awaitable[None]]


@dataclass(slots=True)
class SemanticPhrase:
    phrase: str
    count: int
    kinds: set[str] = field(default_factory=set)
    sources: set[str] = field(default_factory=set)


@dataclass(frozen=True, slots=True)
class SeedSummary:
    seed: str
    total_count: int
    results_count: int
    associations_count: int


@dataclass(frozen=True, slots=True)
class CollectionError:
    seed: str
    message: str


@dataclass(frozen=True, slots=True)
class SemanticReport:
    seeds: tuple[str, ...]
    summaries: tuple[SeedSummary, ...]
    phrases: tuple[SemanticPhrase, ...]
    errors: tuple[CollectionError, ...]
    truncated: bool


class SemanticService:
    def __init__(
        self,
        client: WordstatClient,
        *,
        regions: tuple[str, ...],
        num_phrases: int,
        concurrency: int,
        max_report_phrases: int,
    ) -> None:
        self._client = client
        self._regions = regions
        self._num_phrases = num_phrases
        self._semaphore = asyncio.Semaphore(concurrency)
        self._max_report_phrases = max_report_phrases

    async def collect(
        self,
        seeds: list[str],
        progress: ProgressCallback | None = None,
    ) -> SemanticReport:
        completed = 0
        progress_lock = asyncio.Lock()

        async def fetch(
            seed: str,
        ) -> tuple[str, TopRequestsResponse | None, str | None]:
            nonlocal completed
            try:
                async with self._semaphore:
                    response = await self._client.get_top_requests(
                        seed,
                        num_phrases=self._num_phrases,
                        regions=self._regions,
                    )
                return seed, response, None
            except WordstatError as exc:
                return seed, None, str(exc)
            finally:
                async with progress_lock:
                    completed += 1
                    if progress:
                        await progress(completed, len(seeds))

        fetched = await asyncio.gather(*(fetch(seed) for seed in seeds))
        phrases: dict[str, SemanticPhrase] = {}
        summaries: list[SeedSummary] = []
        errors: list[CollectionError] = []

        for seed, response, error in fetched:
            if error or response is None:
                errors.append(
                    CollectionError(seed=seed, message=error or "Неизвестная ошибка")
                )
                continue

            summaries.append(
                SeedSummary(
                    seed=seed,
                    total_count=response.total_count,
                    results_count=len(response.results),
                    associations_count=len(response.associations),
                )
            )
            _merge_phrase(phrases, seed, response.total_count, "исходный", seed)
            for item in response.results:
                _merge_phrase(phrases, item.phrase, item.count, "вложенный", seed)
            for item in response.associations:
                _merge_phrase(phrases, item.phrase, item.count, "ассоциация", seed)

        sorted_phrases = sorted(
            phrases.values(),
            key=lambda item: (-item.count, normalize_phrase(item.phrase)),
        )
        truncated = len(sorted_phrases) > self._max_report_phrases
        if truncated:
            sorted_phrases = sorted_phrases[: self._max_report_phrases]

        return SemanticReport(
            seeds=tuple(seeds),
            summaries=tuple(summaries),
            phrases=tuple(sorted_phrases),
            errors=tuple(errors),
            truncated=truncated,
        )


def _merge_phrase(
    destination: dict[str, SemanticPhrase],
    phrase: str,
    count: int,
    kind: str,
    source: str,
) -> None:
    key = normalize_phrase(phrase)
    current = destination.get(key)
    if current is None:
        destination[key] = SemanticPhrase(
            phrase=phrase,
            count=count,
            kinds={kind},
            sources={source},
        )
        return
    current.count = max(current.count, count)
    current.kinds.add(kind)
    current.sources.add(source)
