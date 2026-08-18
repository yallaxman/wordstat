from wordstat_bot.formatter import format_markdown
from wordstat_bot.semantic_service import (
    CollectionError,
    SeedSummary,
    SemanticPhrase,
    SemanticReport,
)


def test_formats_report_and_escapes_table_cells() -> None:
    report = SemanticReport(
        seeds=("seo | блог", "ошибка"),
        summaries=(SeedSummary("seo | блог", 100, 1, 1),),
        phrases=(
            SemanticPhrase(
                phrase="seo | продвижение",
                count=42,
                kinds={"вложенный"},
                sources={"seo | блог"},
            ),
        ),
        errors=(CollectionError("ошибка", "Нет доступа"),),
        truncated=False,
    )
    output = format_markdown(report)

    assert "seo \\| продвижение" in output
    assert "| 42 |" in output
    assert "## Ошибки обработки" in output
