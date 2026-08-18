import pytest

from wordstat_bot.parser import SeedParseError, normalize_phrase, parse_seeds


def test_parses_markdown_and_deduplicates() -> None:
    content = """\ufeff# Мои ключи

- seo блог
* **Продвижение сайта**
1. `контент маркетинг`
- [ ] сбор семантики
- SEO   БЛОГ
```text
!точная \"фраза\"
```
"""
    assert parse_seeds(content) == [
        "seo блог",
        "Продвижение сайта",
        "контент маркетинг",
        "сбор семантики",
        '!точная "фраза"',
    ]


def test_preserves_wordstat_operators() -> None:
    assert parse_seeds('+seo -бесплатно | "seo блог"') == [
        '+seo -бесплатно | "seo блог"'
    ]


def test_normalizes_unicode_and_spaces() -> None:
    assert normalize_phrase("ＳＥＯ   Блог") == normalize_phrase("seo блог")


def test_rejects_too_many_seeds() -> None:
    with pytest.raises(SeedParseError, match="больше 2"):
        parse_seeds("one\ntwo\nthree", max_seeds=2)


def test_rejects_empty_markdown() -> None:
    with pytest.raises(SeedParseError):
        parse_seeds("# Заголовок\n---\n```\n```")
