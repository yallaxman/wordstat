from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True, slots=True)
class Settings:
    telegram_bot_token: str
    yandex_api_key: str
    yandex_folder_id: str
    yandex_api_key_id: str | None
    allowed_user_ids: frozenset[int]
    wordstat_regions: tuple[str, ...]
    wordstat_num_phrases: int
    requests_per_second: float
    concurrency: int
    max_seeds: int
    max_input_file_bytes: int
    max_report_phrases: int

    @classmethod
    def from_env(cls, env_file: str | Path = ".env") -> Settings:
        load_dotenv(env_file)

        settings = cls(
            telegram_bot_token=_required("TELEGRAM_BOT_TOKEN"),
            yandex_api_key=_required("YANDEX_API_KEY"),
            yandex_folder_id=_required("YANDEX_FOLDER_ID"),
            yandex_api_key_id=os.getenv("YANDEX_API_KEY_ID") or None,
            allowed_user_ids=frozenset(
                _parse_csv_ints(os.getenv("TELEGRAM_ALLOWED_USER_IDS", ""))
            ),
            wordstat_regions=tuple(_parse_csv(os.getenv("WORDSTAT_REGIONS", "225"))),
            wordstat_num_phrases=_get_int("WORDSTAT_NUM_PHRASES", 500),
            requests_per_second=_get_float("WORDSTAT_REQUESTS_PER_SECOND", 5.0),
            concurrency=_get_int("WORDSTAT_CONCURRENCY", 3),
            max_seeds=_get_int("MAX_SEEDS", 50),
            max_input_file_bytes=_get_int("MAX_INPUT_FILE_BYTES", 1_048_576),
            max_report_phrases=_get_int("MAX_REPORT_PHRASES", 20_000),
        )
        settings._validate()
        return settings

    def _validate(self) -> None:
        if not 1 <= self.wordstat_num_phrases <= 2_000:
            raise ValueError("WORDSTAT_NUM_PHRASES должен быть от 1 до 2000")
        if not 0 < self.requests_per_second <= 10:
            raise ValueError("WORDSTAT_REQUESTS_PER_SECOND должен быть от 0 до 10")
        if not 1 <= self.concurrency <= 10:
            raise ValueError("WORDSTAT_CONCURRENCY должен быть от 1 до 10")
        if not 1 <= self.max_seeds <= 100:
            raise ValueError("MAX_SEEDS должен быть от 1 до 100")
        if not self.wordstat_regions:
            raise ValueError("WORDSTAT_REGIONS должен содержать хотя бы один регион")


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"Не задана обязательная переменная {name}")
    return value


def _parse_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _parse_csv_ints(value: str) -> list[int]:
    try:
        return [int(item) for item in _parse_csv(value)]
    except ValueError as exc:
        raise ValueError(
            "TELEGRAM_ALLOWED_USER_IDS должен содержать числовые ID"
        ) from exc


def _get_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise ValueError(f"{name} должен быть целым числом") from exc


def _get_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError as exc:
        raise ValueError(f"{name} должен быть числом") from exc
