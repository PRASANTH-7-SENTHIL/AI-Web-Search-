"""Advanced source verification: URL normalization, deduplication, domain & conflict checks."""

import re
from dataclasses import dataclass, field
from typing import Dict, List
from urllib.parse import urlparse, urlunparse

from app.schemas.search_schema import SourceResult

_NUMBER_UNIT_PATTERN = re.compile(r"\b(\d+(?:\.\d+)?)\s*(%|percent|million|billion|trillion|gb|mb|ms|seconds|years)(?=\s|[.,;:]|$)", re.I)


@dataclass(frozen=True)
class VerifiedSource:
    title: str
    url: str
    domain: str
    snippet: str
    score: float
    verified: bool
    citation_index: int


@dataclass(frozen=True)
class VerificationReport:
    sources: List[VerifiedSource] = field(default_factory=list)
    duplicates_removed: int = 0
    potential_conflicts: List[str] = field(default_factory=list)


def normalize_url(raw_url: str) -> str:
    parsed = urlparse((raw_url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    clean_path = parsed.path.rstrip("/")
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), clean_path, "", "", ""))


def extract_domain(raw_url: str) -> str:
    parsed = urlparse((raw_url or "").strip())
    host = (parsed.netloc or "").lower()
    return host.removeprefix("www.")


def detect_numeric_conflicts(sources: List[VerifiedSource]) -> List[str]:
    """Flag when distinct sources report different percentage/magnitude figures on the same unit."""
    by_unit: Dict[str, Dict[str, int]] = {}
    for src in sources:
        for val, unit in _NUMBER_UNIT_PATTERN.findall(src.snippet):
            norm_unit = unit.lower()
            if norm_unit == "percent":
                norm_unit = "%"
            by_unit.setdefault(norm_unit, {})[val] = src.citation_index

    conflicts: List[str] = []
    for unit, value_map in by_unit.items():
        if len(value_map) >= 2:
            distinct_citations = set(value_map.values())
            if len(distinct_citations) >= 2:
                summary = ", ".join(f"{v}{unit} [source {idx}]" for v, idx in list(value_map.items())[:3])
                conflicts.append(f"Potentially differing '{unit}' figures across sources: {summary}")
    return conflicts


def verify_and_deduplicate_sources(raw_sources: List[SourceResult]) -> VerificationReport:
    """Validate URLs, deduplicate repeated sources, rank by relevance, and flag conflicts."""
    seen: Dict[str, SourceResult] = {}
    duplicates = 0

    for src in raw_sources:
        norm = normalize_url(src.url)
        if not norm:
            continue
        if norm in seen:
            duplicates += 1
            if (src.score or 0.0) > (seen[norm].score or 0.0):
                seen[norm] = src
            continue
        seen[norm] = src

    ordered = sorted(seen.values(), key=lambda s: float(s.score or 0.0), reverse=True)
    verified_list: List[VerifiedSource] = []
    for idx, src in enumerate(ordered, start=1):
        domain = extract_domain(src.url)
        snippet = (src.content or "").strip()
        verified_list.append(
            VerifiedSource(
                title=src.title.strip() or domain,
                url=src.url.strip(),
                domain=domain,
                snippet=snippet,
                score=round(float(src.score or 0.0), 4),
                verified=bool(domain and snippet),
                citation_index=idx,
            )
        )

    conflicts = detect_numeric_conflicts(verified_list)
    return VerificationReport(
        sources=verified_list,
        duplicates_removed=duplicates,
        potential_conflicts=conflicts,
    )
