from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import re
from urllib.parse import urlparse

import httpx

from app.config import Settings


STOP_WORDS = {
    "about", "after", "against", "also", "among", "and", "because", "before", "being", "between", "build", "business",
    "could", "create", "develop", "document", "each", "from", "future", "give", "into", "make", "need", "plan",
    "launching", "milestones", "planning", "priorities", "provide", "report", "research", "risks", "roadmap", "should", "show", "small", "strategy", "task", "team", "their", "these",
    "the", "through", "using", "what", "when", "where", "which", "with", "would", "year", "years",
}
PIPELINE_TERMS = {
    "agent", "analysis", "analytical", "build-vs-buy", "citation", "decision map", "framework", "memo", "orchestrator",
    "pipeline", "prompt", "synthesis", "template", "workflow",
}
META_SOURCE_MARKERS = {
    "ai prompt", "prompt engineering", "prompt template", "prompt library", "prompts library", "prompt generator",
    "claude code playbook", "nalanda prompts", "strategic analysis framework - ai",
}
AGGREGATOR_MARKERS = {
    "statistics", "stats", "roundup", "top 100", "trends to know", "facts and figures", "price index", "live tracker",
    "gitnux", "exploding topics", "blogspot", "medium.com",
}
AUTHORITATIVE_DOMAINS = {
    "bloomberg.com", "cnbc.com", "forbes.com", "ft.com", "ibisworld.com", "marketwatch.com",
    "mckinsey.com", "mordorintelligence.com", "nytimes.com", "reuters.com", "sec.gov",
    "statista.com", "wsj.com", "grandviewresearch.com",
}
DOMAIN_SYNONYMS = {
    "apparel": {"clothing", "dress", "fashion", "garment"},
    "clothing": {"apparel", "dress", "fashion", "garment"},
    "custom": {"customizable", "customisation", "customization", "made-to-order", "personalized"},
    "customizable": {"custom", "customisation", "customization", "made-to-order", "personalized"},
    "dress": {"apparel", "clothing", "fashion", "garment"},
    "fashion": {"apparel", "clothing", "dress", "garment"},
}


@dataclass(frozen=True)
class RetrievedSource:
    title: str
    url: str
    excerpt: str
    provider: str
    relevance_score: float | None = None

    @property
    def authority(self) -> str:
        return source_authority(self.title, self.url)

    @property
    def content_hash(self) -> str:
        return sha256(self.excerpt.encode("utf-8")).hexdigest()


class RetrievalService:
    def __init__(self, config: Settings):
        self.config = config

    @property
    def enabled(self) -> bool:
        return self.config.search_provider == "exa" and bool(self.config.exa_api_key)

    async def search(self, query: str, additional_queries: list[str] | None = None, full_text: bool = True) -> list[RetrievedSource]:
        if not self.enabled:
            return []
        payload = {
            "query": query,
            "type": "auto",
            "numResults": min(max(self.config.search_max_results, 1), 10),
            "contents": {"text": full_text, "highlights": {"query": query}},
            "systemPrompt": "Prioritize official company pages, filings, established market-research firms, and current financial/business press. Demote roundup and generic statistics pages. Return full evidence excerpts, dates, prices, retention/unit-economics signals, and operational events when relevant.",
        }
        if additional_queries:
            payload["additionalQueries"] = additional_queries[:5]
        async with httpx.AsyncClient(timeout=45) as client:
            response = await client.post(
                "https://api.exa.ai/search",
                headers={"x-api-key": self.config.exa_api_key},
                json=payload,
            )
            response.raise_for_status()
        sources: list[RetrievedSource] = []
        for item in response.json().get("results", []):
            url = str(item.get("url", "")).strip()
            highlights = item.get("highlights") or []
            excerpt = str(item.get("text", "")).strip() if full_text else ""
            if not excerpt:
                excerpt = "\n\n".join(str(value).strip() for value in highlights if str(value).strip())
            if not url.startswith(("https://", "http://")) or not excerpt:
                continue
            highlight_scores = item.get("highlightScores") or []
            relevance_score = max((float(score) for score in highlight_scores), default=None)
            sources.append(RetrievedSource(
                title=str(item.get("title") or url).strip()[:500],
                url=url[:4000],
                excerpt=excerpt[:12000],
                provider="exa",
                relevance_score=relevance_score,
            ))
        return sources


def build_search_queries(prompt: str) -> list[str]:
    """Create broad-but-distinct evidence searches without another model call."""
    compact = domain_subject(prompt)
    queries = [
        compact,
        f"{compact} official primary source data table dataset",
        f"{compact} historical year by year values statistics",
        f"{compact} methodology forecast report",
    ]
    unique: list[str] = []
    for query in queries:
        if query and query.lower() not in {item.lower() for item in unique}:
            unique.append(query[:1000])
    return unique


def build_planning_search_queries(prompt: str, competitors: list[str] | None = None) -> list[str]:
    """Build independent strategy-research angles instead of one generic batch."""
    subject = domain_subject(prompt)
    year = next(iter(re.findall(r"\b(?:19|20)\d{2}\b", prompt)), "2026")
    queries = [
        f"{subject} competitors official current pricing",
        f"{subject} industry news disruption problems supply chain fulfillment {year}",
        f"{subject} customer retention churn cohort unit economics",
        f"{subject} market size Mordor Intelligence IBISWorld Grand View Research",
        f"{subject} pricing changes financial business press {year}",
    ]
    for competitor in (competitors or [])[:5]:
        name = " ".join(str(competitor).split())[:120]
        if name:
            queries.append(f"{name} official pricing {year}")
    return list(dict.fromkeys(query[:1000] for query in queries if query.strip()))


def build_claim_search_queries(prompt: str, claim: str) -> list[str]:
    subject, gap = domain_subject(prompt), domain_subject(claim)
    return list(dict.fromkeys([
        f"{subject} {gap} official source",
        f"{subject} {gap} Reuters company filing market research",
    ]))


def source_authority(title: str, url: str) -> str:
    sample = f"{title} {url}".lower()
    if any(marker in sample for marker in AGGREGATOR_MARKERS):
        return "aggregator"
    hostname = (urlparse(url).hostname or "").lower().removeprefix("www.")
    if any(hostname == domain or hostname.endswith(f".{domain}") for domain in AUTHORITATIVE_DOMAINS):
        return "authoritative"
    parsed = urlparse(url)
    stem = re.sub(r"[^a-z0-9]", "", hostname.split(".")[0])
    title_compact = re.sub(r"[^a-z0-9]", "", title.lower())
    official_path = parsed.path in {"", "/"} or bool(re.search(r"/(about|menu|menus|plans?|products?|services?|shop)(?:/|$)", parsed.path.lower()))
    if stem and len(stem) >= 4 and stem in title_compact and official_path:
        return "primary"
    return "secondary"


def rank_sources(sources: list[RetrievedSource], limit: int = 16) -> list[RetrievedSource]:
    authority_rank = {"primary": 0, "authoritative": 1, "secondary": 2, "aggregator": 3}
    unique: dict[str, RetrievedSource] = {}
    for source in sources:
        existing = unique.get(source.url)
        if existing is None or (source.relevance_score or 0) > (existing.relevance_score or 0):
            unique[source.url] = source
    return sorted(
        unique.values(),
        key=lambda source: (authority_rank[source.authority], -(source.relevance_score or 0)),
    )[:limit]


def _tokens(value: str) -> set[str]:
    tokens = {token.lower().strip("-_") for token in re.findall(r"[A-Za-z][A-Za-z-]{2,}", value)}
    return {token for token in tokens if token not in STOP_WORDS and token not in PIPELINE_TERMS}


def domain_terms(prompt: str) -> set[str]:
    terms = _tokens(prompt)
    expanded = set(terms)
    for term in terms:
        expanded.update(DOMAIN_SYNONYMS.get(term, set()))
    return expanded


def domain_subject(prompt: str) -> str:
    """Remove pipeline/meta language while retaining the user's subject matter."""
    compact = " ".join(prompt.split())[:900]
    for phrase in sorted(PIPELINE_TERMS, key=len, reverse=True):
        compact = re.sub(rf"\b{re.escape(phrase)}\b", " ", compact, flags=re.IGNORECASE)
    ordered_terms: list[str] = []
    for match in re.findall(r"[A-Za-z][A-Za-z0-9-]{2,}|\b(?:19|20)\d{2}\b", compact):
        token = match.lower().strip("-_")
        if token in STOP_WORDS or token in PIPELINE_TERMS or token in ordered_terms:
            continue
        ordered_terms.append(token)
    return " ".join(ordered_terms[:18]) or " ".join(sorted(domain_terms(prompt)))


def is_meta_prompt_source(source: RetrievedSource) -> bool:
    sample = f"{source.title} {source.url} {source.excerpt[:1500]}".lower()
    return any(marker in sample for marker in META_SOURCE_MARKERS)


def source_is_relevant(prompt: str, source: RetrievedSource) -> bool:
    if is_meta_prompt_source(source):
        return False
    anchors = domain_terms(prompt)
    if not anchors:
        return True
    source_terms = _tokens(f"{source.title} {source.excerpt[:5000]}")
    expanded_source = set(source_terms)
    for term in source_terms:
        expanded_source.update(DOMAIN_SYNONYMS.get(term, set()))
    return len(anchors & expanded_source) >= 2


def filter_relevant_sources(prompt: str, sources: list[RetrievedSource]) -> list[RetrievedSource]:
    return [source for source in sources if source_is_relevant(prompt, source)]


def source_relevant_to_claim(prompt: str, claim_text: str, source: dict) -> bool:
    candidate = RetrievedSource(
        title=str(source.get("title") or ""), url=str(source.get("url") or ""),
        excerpt=str(source.get("excerpt") or ""), provider=str(source.get("provider") or "unknown"),
    )
    if is_meta_prompt_source(candidate):
        return False
    claim_terms = domain_terms(claim_text)
    source_terms = domain_terms(f"{candidate.title} {candidate.excerpt[:5000]}")
    direct_overlap = claim_terms & source_terms
    # The source must support the claim's own subject. Merely belonging to the
    # task's broad domain is insufficient (for example, a fashion market page
    # cannot substantiate an unrelated partnership/integration claim).
    required_overlap = 1 if len(claim_terms) <= 2 else 2
    return len(direct_overlap) >= required_overlap


def select_claim_sources(prompt: str, claim_text: str, source_ids: list[str], catalog: dict[str, dict], limit: int = 4) -> list[str]:
    """Return only the strongest claim-specific evidence, never the whole task pool."""
    authority_weight = {"primary": 4, "authoritative": 3, "secondary": 2, "aggregator": 0}
    claim_terms = domain_terms(claim_text)
    ranked: list[tuple[float, str]] = []
    for source_id in dict.fromkeys(str(value) for value in source_ids):
        source = catalog.get(source_id)
        if source is None or not source_relevant_to_claim(prompt, claim_text, source):
            continue
        source_terms = domain_terms(f"{source.get('title', '')} {source.get('excerpt', '')[:5000]}")
        overlap = len(claim_terms & source_terms)
        score = overlap * 2 + authority_weight.get(str(source.get("authority") or "secondary"), 1)
        ranked.append((score, source_id))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    return [source_id for _, source_id in ranked[:limit]]


def needs_numeric_evidence(prompt: str) -> bool:
    return bool(re.search(r"\b(price|cost|graph|chart|trend|forecast|prediction|histor|year|statistics?|benchmark|rate|percentage|dataset)\b", prompt, re.IGNORECASE))


def has_usable_numeric_evidence(sources: list[RetrievedSource]) -> bool:
    text = "\n".join(source.excerpt for source in sources)
    numbers = re.findall(r"(?<![A-Za-z])(?:[$€£₹]\s*)?\d+(?:[.,]\d+)?\s*(?:%|USD|EUR|GBP|INR|GB|TB)?", text, re.IGNORECASE)
    periods = set(re.findall(r"\b(?:19|20)\d{2}\b|\b[1-4]Q\d{2,4}\b", text, re.IGNORECASE))
    return len(numbers) >= 8 and len(periods) >= 2
