from __future__ import annotations

import re
import unicodedata


class SeedParseError(ValueError):
    """Raised when input does not contain valid seed phrases."""


_CHECKBOX_PREFIX = re.compile(r"^\s*[-*+]\s+\[[ xX]\]\s+")
_BULLET_PREFIX = re.compile(r"^\s*[-*+]\s+")
_ORDERED_PREFIX = re.compile(r"^\s*\d+[.)]\s+")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+")
_BLOCKQUOTE = re.compile(r"^\s*>\s?")
_TABLE_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")
_HORIZONTAL_RULE = re.compile(r"^\s{0,3}((\*\s*){3,}|(-\s*){3,}|(_\s*){3,})$")
_MARKDOWN_LINK = re.compile(r"^\[([^]]+)]\([^)]*\)$")


def normalize_phrase(phrase: str) -> str:
    normalized = unicodedata.normalize("NFKC", phrase)
    return " ".join(normalized.split()).casefold()


def parse_seeds(content: str, max_seeds: int = 50) -> list[str]:
    """Parse one-phrase-per-line text or a simple Markdown list."""
    if not content or not content.strip():
        raise SeedParseError("В сообщении или файле нет ключевых запросов")

    seeds: list[str] = []
    seen: set[str] = set()

    for raw_line in content.lstrip("\ufeff").splitlines():
        phrase = _clean_line(raw_line)
        if not phrase:
            continue
        if len(phrase) > 400:
            raise SeedParseError(f"Запрос длиннее 400 символов: {phrase[:80]}…")

        key = normalize_phrase(phrase)
        if key in seen:
            continue
        seen.add(key)
        seeds.append(phrase)

        if len(seeds) > max_seeds:
            raise SeedParseError(
                f"Получено больше {max_seeds} уникальных запросов. Разделите список на части."
            )

    if not seeds:
        raise SeedParseError("После разбора Markdown ключевых запросов не найдено")
    return seeds


def _clean_line(line: str) -> str:
    value = line.strip()
    if not value or value.startswith(("```", "~~~")):
        return ""
    if (
        _HEADING.match(value)
        or _TABLE_SEPARATOR.match(value)
        or _HORIZONTAL_RULE.match(value)
    ):
        return ""

    value = _BLOCKQUOTE.sub("", value, count=1)
    value = _CHECKBOX_PREFIX.sub("", value, count=1)
    value = _BULLET_PREFIX.sub("", value, count=1)
    value = _ORDERED_PREFIX.sub("", value, count=1)

    # For a Markdown table, the first non-empty cell is treated as a phrase.
    if "|" in value and value.startswith("|"):
        cells = [cell.strip() for cell in value.strip("|").split("|")]
        value = next((cell for cell in cells if cell), "")

    link = _MARKDOWN_LINK.fullmatch(value)
    if link:
        value = link.group(1)

    # Remove only paired inline wrappers. Wordstat operators stay intact.
    for wrapper in ("**", "__", "`", "*", "_"):
        if (
            value.startswith(wrapper)
            and value.endswith(wrapper)
            and len(value) > 2 * len(wrapper)
        ):
            value = value[len(wrapper) : -len(wrapper)].strip()
            break

    return " ".join(value.split())
