from __future__ import annotations

from datetime import datetime

from .semantic_service import SemanticReport


def format_markdown(report: SemanticReport) -> str:
    lines = [
        "# Семантическое ядро из Яндекс Вордстата",
        "",
        f"- Дата сбора: {datetime.now().astimezone():%Y-%m-%d %H:%M:%S %Z}",
        f"- Исходных запросов: {len(report.seeds)}",
        f"- Успешно обработано: {len(report.summaries)}",
        f"- Ошибок: {len(report.errors)}",
        f"- Уникальных фраз в отчёте: {len(report.phrases)}",
        "- Региональная и временная частотность соответствует ответу Wordstat API.",
        "",
    ]
    if report.truncated:
        lines.extend(
            [
                "> Результат ограничен настройкой MAX_REPORT_PHRASES.",
                "",
            ]
        )

    lines.extend(
        [
            "## Исходные запросы",
            "",
            "| Запрос | Общая частотность | Вложенных | Ассоциаций |",
            "|---|---:|---:|---:|",
        ]
    )
    summary_by_seed = {summary.seed: summary for summary in report.summaries}
    error_seeds = {error.seed for error in report.errors}
    for seed in report.seeds:
        summary = summary_by_seed.get(seed)
        if summary:
            lines.append(
                f"| {_cell(seed)} | {summary.total_count} | "
                f"{summary.results_count} | {summary.associations_count} |"
            )
        elif seed in error_seeds:
            lines.append(f"| {_cell(seed)} | ошибка | — | — |")

    lines.extend(
        [
            "",
            "## Собранная семантика",
            "",
            "| Ключевой запрос | Частотность | Тип | Исходные запросы |",
            "|---|---:|---|---|",
        ]
    )
    for item in report.phrases:
        sources = sorted(item.sources, key=str.casefold)
        shown_sources = sources[:5]
        source_text = ", ".join(shown_sources)
        if len(sources) > len(shown_sources):
            source_text += f" (+{len(sources) - len(shown_sources)})"
        lines.append(
            f"| {_cell(item.phrase)} | {item.count} | "
            f"{_cell(', '.join(sorted(item.kinds)))} | {_cell(source_text)} |"
        )

    if not report.phrases:
        lines.append("| Результаты отсутствуют | 0 | — | — |")

    if report.errors:
        lines.extend(["", "## Ошибки обработки", ""])
        for error in report.errors:
            lines.append(f"- **{_inline(error.seed)}:** {_inline(error.message)}")

    lines.extend(
        [
            "",
            "---",
            "",
            "Частотность одинаковой фразы при нескольких источниках указана по максимальному значению.",
            "",
        ]
    )
    return "\n".join(lines)


def report_filename() -> str:
    return f"wordstat_semantics_{datetime.now().astimezone():%Y%m%d_%H%M%S}.md"


def _cell(value: str) -> str:
    return value.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def _inline(value: str) -> str:
    return value.replace("\\", "\\\\").replace("*", "\\*").replace("`", "\\`")
