from wordstat_bot.semantic_service import SemanticService
from wordstat_bot.wordstat_client import TopRequestsResponse, WordstatItem


class FakeClient:
    async def get_top_requests(self, phrase, *, num_phrases, regions):
        return TopRequestsResponse(
            total_count=100,
            results=(WordstatItem("Общий запрос", 50),),
            associations=(
                WordstatItem("общий   запрос", 60),
                WordstatItem("Ассоциация", 10),
            ),
        )


async def test_collects_and_deduplicates() -> None:
    service = SemanticService(
        FakeClient(),  # type: ignore[arg-type]
        regions=("225",),
        num_phrases=500,
        concurrency=2,
        max_report_phrases=100,
    )
    report = await service.collect(["Первый", "Второй"])

    common = next(item for item in report.phrases if item.phrase == "Общий запрос")
    assert common.count == 60
    assert common.kinds == {"вложенный", "ассоциация"}
    assert common.sources == {"Первый", "Второй"}
    assert len(report.summaries) == 2
