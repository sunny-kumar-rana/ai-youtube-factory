import asyncio
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.research_dossier import ResearchDossier
from app.models.research_source import ResearchSource
from app.models.topic import Topic
from app.services.discovery import FeedEntry, _fetch_feed


@dataclass(frozen=True)
class ResearchCollectionResult:
    sources: list[ResearchSource]
    failures: list[str]


def _topic_terms(topic: Topic) -> set[str]:
    return {
        word
        for word in topic.normalized_title.split()
        if len(word) >= 4
    }


def _matches_topic(entry: FeedEntry, terms: set[str]) -> bool:
    if not terms:
        return True
    text = f"{entry.title} {entry.summary or ''}".lower()
    return any(term in text for term in terms)


async def collect_feed_entries(
    feeds: list[str],
    topic: Topic,
    limit: int,
    timeout: float = 10.0,
    retries: int = 2,
    rate_limit_seconds: float = 0.25,
) -> tuple[list[tuple[FeedEntry, str]], list[str]]:
    entries: list[tuple[FeedEntry, str]] = []
    failures: list[str] = []
    terms = _topic_terms(topic)
    for feed in feeds:
        if entries:
            await asyncio.sleep(rate_limit_seconds)
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                feed_entries = await asyncio.to_thread(_fetch_feed, feed, timeout)
                entries.extend(
                    (entry, feed) for entry in feed_entries if _matches_topic(entry, terms)
                )
                break
            except (HTTPError, URLError, TimeoutError, ET.ParseError, OSError) as exc:
                last_error = exc
                if attempt < retries:
                    await asyncio.sleep(0.5 * (attempt + 1))
        else:
            failures.append(f"{feed}: {last_error}")
        if len(entries) >= limit:
            break
    return entries[:limit], failures


def build_dossier(topic: Topic, sources: list[ResearchSource]) -> ResearchDossier:
    observations = [
        {
            "source_id": str(source.id),
            "text": source.summary or source.extracted_content or "",
            "verification_status": source.verification_status,
            "note": "Source-reported observation; not independently verified.",
        }
        for source in sources
    ]
    bibliography = [
        {
            "title": source.title,
            "url": source.url,
            "publisher": source.publisher,
            "author": source.author,
            "publication_date": source.publication_date.isoformat()
            if source.publication_date
            else None,
        }
        for source in sources
    ]
    return ResearchDossier(
        topic=topic,
        topic_overview=topic.summary,
        central_question=f"What explains {topic.title}?",
        historical_scientific_context=None,
        important_facts=observations,
        supporting_evidence=[],
        conflicting_evidence=[],
        unverified_claims=[],
        research_gaps=[
            "Independent primary-source review is required.",
            "Claims must be added and verified against linked sources.",
        ],
        narrative_angles=[
            "Follow the causal chain behind the topic.",
            "Contrast source-reported observations with independent evidence.",
        ],
        visual_opportunities=[
            "Maps, diagrams, archival material, and process illustrations should be assessed during treatment development."
        ],
        bibliography=bibliography,
    )


async def collect_research(
    db: Session,
    topic: Topic,
    feeds: list[str],
    limit: int,
) -> ResearchCollectionResult:
    entries, failures = await collect_feed_entries(feeds, topic, limit)
    sources: list[ResearchSource] = []
    for entry, _feed in entries:
        existing = db.scalar(
            select(ResearchSource).where(
                ResearchSource.topic_id == topic.id,
                ResearchSource.url == entry.url,
            )
        )
        if existing is not None:
            sources.append(existing)
            continue
        source = ResearchSource(
            topic_id=topic.id,
            title=entry.title,
            url=entry.url,
            publisher=entry.publisher,
            author=entry.author,
            publication_date=entry.published_at,
            retrieved_at=datetime.now(UTC),
            accessed_at=datetime.now(UTC),
            source_type="secondary",
            extracted_content=entry.summary,
            summary=entry.summary,
            research_notes="Collected from a configured RSS/Atom feed; requires editorial verification.",
        )
        db.add(source)
        db.flush()
        sources.append(source)

    dossier = db.scalar(
        select(ResearchDossier).where(ResearchDossier.topic_id == topic.id)
    )
    if dossier is None:
        dossier = build_dossier(topic, sources)
        db.add(dossier)
    else:
        rebuilt = build_dossier(topic, sources)
        for field in (
            "topic_overview",
            "central_question",
            "historical_scientific_context",
            "important_facts",
            "supporting_evidence",
            "conflicting_evidence",
            "unverified_claims",
            "research_gaps",
            "narrative_angles",
            "visual_opportunities",
            "bibliography",
        ):
            setattr(dossier, field, getattr(rebuilt, field))
    if topic.status != "approved":
        topic.status = "researched"
    db.commit()
    db.refresh(dossier)
    return ResearchCollectionResult(sources=sources, failures=failures)
