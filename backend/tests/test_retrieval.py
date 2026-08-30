import asyncio
from types import SimpleNamespace

from app.services import retrieval


class FakeResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {
            "results": [
                {
                    "title": "Real source",
                    "url": "https://example.com/evidence",
                    "text": "Full page with values for 2024: $12.50 and 2025: $14.00.",
                    "highlights": ["Relevant evidence excerpt."],
                    "highlightScores": [0.91],
                },
                {"title": "Invalid", "url": "javascript:bad", "highlights": ["Ignored"]},
            ]
        }


class FakeClient:
    def __init__(self, *args, **kwargs):
        self.request = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, url, **kwargs):
        self.request = (url, kwargs)
        return FakeResponse()


def test_disabled_retrieval_returns_no_sources() -> None:
    service = retrieval.RetrievalService(SimpleNamespace(search_provider="disabled", exa_api_key="", search_max_results=5))
    assert asyncio.run(service.search("query")) == []


def test_exa_results_are_normalised_and_unsafe_urls_are_rejected(monkeypatch) -> None:
    monkeypatch.setattr(retrieval.httpx, "AsyncClient", FakeClient)
    service = retrieval.RetrievalService(SimpleNamespace(search_provider="exa", exa_api_key="secret", search_max_results=5))
    sources = asyncio.run(service.search("query"))
    assert len(sources) == 1
    assert sources[0].url == "https://example.com/evidence"
    assert sources[0].provider == "exa"
    assert sources[0].relevance_score == 0.91
    assert sources[0].excerpt.startswith("Full page")
    assert len(sources[0].content_hash) == 64


def test_search_query_expansion_and_numeric_completeness() -> None:
    queries = retrieval.build_search_queries("Graph RAM prices over five years")
    assert len(queries) == 4
    assert any("historical year by year" in query for query in queries)
    assert retrieval.needs_numeric_evidence("Show a price chart")
    sources = [
        retrieval.RetrievedSource(
            title="Dataset", url="https://example.com/data", provider="exa",
            excerpt="2021 1.0 2.0 3.0 4.0 2022 5.0 6.0 7.0 8.0",
        )
    ]
    assert retrieval.has_usable_numeric_evidence(sources)


def test_search_queries_remove_pipeline_meta_language() -> None:
    queries = retrieval.build_search_queries(
        "Build a strategic analysis framework and decision map for entering the customizable dress D2C market"
    )
    combined = " ".join(queries).lower()
    assert "strategic analysis framework" not in combined
    assert "decision map" not in combined
    assert "customizable dress" in combined


def test_source_relevance_rejects_prompt_templates() -> None:
    prompt = "Create a market-entry roadmap for a customizable dress D2C business"
    sources = [
        retrieval.RetrievedSource(
            title="Management Consulting Strategic Analysis Framework - AI Prompt",
            url="https://prompts.example/strategy", provider="exa",
            excerpt="A reusable prompt template for strategic analysis and decision maps.",
        ),
        retrieval.RetrievedSource(
            title="Made-to-order apparel market outlook",
            url="https://market.example/apparel", provider="exa",
            excerpt="Custom clothing and direct-to-consumer fashion market revenue and competitor data.",
        ),
    ]
    relevant = retrieval.filter_relevant_sources(prompt, sources)
    assert [source.title for source in relevant] == ["Made-to-order apparel market outlook"]
    assert not retrieval.source_relevant_to_claim(prompt, "Custom dress market size is growing", {
        "title": sources[0].title, "url": sources[0].url, "excerpt": sources[0].excerpt, "provider": "exa",
    })
    assert retrieval.source_relevant_to_claim(prompt, "Custom dress market size is growing", {
        "title": sources[1].title, "url": sources[1].url, "excerpt": sources[1].excerpt, "provider": "exa",
    })
    assert not retrieval.source_relevant_to_claim(prompt, "Explore platform integrations and partnerships", {
        "title": sources[1].title, "url": sources[1].url, "excerpt": sources[1].excerpt, "provider": "exa",
    })


def test_planning_queries_cover_pricing_news_retention_and_named_research() -> None:
    queries = retrieval.build_planning_search_queries("Enter the meal-kit market in 2026", ["HelloFresh"])
    combined = "\n".join(queries).lower()
    assert "official current pricing" in combined
    assert "news disruption problems supply chain fulfillment 2026" in combined
    assert "customer retention churn cohort unit economics" in combined
    assert "mordor intelligence ibisworld grand view research" in combined
    assert "hellofresh official pricing 2026" in combined


def test_authority_ranking_prefers_official_and_research_sources() -> None:
    sources = [
        retrieval.RetrievedSource("110+ Meal Kit Industry Stats", "https://stats.example/meal-kits", "Meal kit roundup statistics", "exa", 0.99),
        retrieval.RetrievedSource("HelloFresh Plans and Pricing", "https://www.hellofresh.com/plans", "Current official subscription prices", "exa", 0.7),
        retrieval.RetrievedSource("Meal Kit Market Size", "https://www.mordorintelligence.com/industry-reports/meal-kit-market", "Market research", "exa", 0.8),
    ]
    ranked = retrieval.rank_sources(sources)
    assert [source.authority for source in ranked] == ["primary", "authoritative", "aggregator"]


def test_claim_sources_are_specific_authoritative_and_capped() -> None:
    prompt = "Compare Cody and Cursor enterprise pricing"
    catalog = {
        "cody": {"title": "Cody Enterprise", "excerpt": "Cody Enterprise pricing for organizations.", "authority": "primary"},
        "cursor": {"title": "Cursor pricing", "excerpt": "Cursor Business pricing.", "authority": "primary"},
        **{f"cody-{index}": {"title": "Cody review", "excerpt": "Cody Enterprise pricing review.", "authority": "secondary"} for index in range(6)},
    }
    selected = retrieval.select_claim_sources(prompt, "Cody Enterprise has organization pricing", list(catalog), catalog)
    assert len(selected) <= 4
    assert "cody" in selected
    assert "cursor" not in selected
