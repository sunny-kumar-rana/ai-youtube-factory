import asyncio
import hashlib
import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.topic import Topic
from app.services.topic_scoring import score_topic


@dataclass(frozen=True)
class FeedEntry:
    title: str
    url: str
    summary: str | None
    publisher: str | None
    author: str | None
    published_at: datetime | None


@dataclass(frozen=True)
class TopicCandidate:
    title: str
    summary: str | None
    url: str
    publisher: str | None
    provider: str
    retrieved_at: datetime
    category: str

    @property
    def normalized_title(self) -> str:
        return normalize_title(self.title)

    @property
    def dedupe_key(self) -> str:
        return hashlib.sha256(self.normalized_title.encode()).hexdigest()


@dataclass(frozen=True)
class DiscoveryResult:
    candidates: list[TopicCandidate]
    failures: list[str]


def normalize_title(title: str) -> str:
    normalized = re.sub(r"[^a-z0-9 ]+", " ", title.lower())
    return re.sub(r"\s+", " ", normalized).strip()


def infer_category(title: str, summary: str | None) -> str:
    text = f"{title} {summary or ''}".lower()
    category_terms = (
        # Use specific terms and give science/engineering signals precedence over
        # incidental words such as "history" in a feed summary.
        ("science_technology_mysteries", ("science", "spacecraft", "space station", "quantum", "technology", "mystery")),
        ("unusual_inventions_engineering", ("invention", "inventor", "engineering", "machine", "bridge", "robot")),
        ("hidden_systems_infrastructure", ("infrastructure", "network", "power grid", "pipeline", "tunnel")),
        ("extraordinary_places_communities", ("island", "village", "community", "city", "place")),
        ("forgotten_history", ("forgotten", "ancient", "history", "war", "empire", "archaeology")),
        ("obscure_discoveries", ("discovery", "found", "consequence", "research")),
    )
    for category, terms in category_terms:
        if any(re.search(rf"\b{re.escape(term)}\b", text) for term in terms):
            return category
    return "ordinary_things_explained"


def is_documentary_candidate(title: str) -> bool:
    """Exclude feed housekeeping and promotional roundups from active discovery."""
    normalized = normalize_title(title)
    excluded_patterns = (
        r"\bvolume \d+\b",
        r"\bissue \d+\b",
        r"\bnewsletter\b",
        r"\bweekly roundup\b",
        r"\bnews roundup\b",
        r"\broundup\b",
        r"\bwrap up workweek\b",
        r"\bour \d+ favorite .* projects\b",
        r"\bcareer fair\b",
    )
    return not any(re.search(pattern, normalized) for pattern in excluded_patterns)


def _strip_markup(value: str | None) -> str | None:
    if not value:
        return None
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value))).strip()


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        from email.utils import parsedate_to_datetime

        parsed = parsedate_to_datetime(value)
        return parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except (TypeError, ValueError, IndexError):
        return None


def parse_feed(payload: bytes) -> list[FeedEntry]:
    root = ET.fromstring(payload)
    entries: list[FeedEntry] = []
    feed_publisher = (
        root.findtext("./channel/title")
        or root.findtext("{http://www.w3.org/2005/Atom}title")
    )
    for node in root.findall(".//item") + root.findall(".//{http://www.w3.org/2005/Atom}entry"):
        title = node.findtext("title") or node.findtext("{http://www.w3.org/2005/Atom}title")
        if not title:
            continue
        link = node.findtext("link")
        if not link:
            atom_link = node.find("{http://www.w3.org/2005/Atom}link")
            link = atom_link.attrib.get("href") if atom_link is not None else None
        if not link:
            continue
        summary = (
            node.findtext("description")
            or node.findtext("summary")
            or node.findtext("{http://www.w3.org/2005/Atom}summary")
            or node.findtext("{http://purl.org/rss/1.0/modules/content/}encoded")
        )
        publisher = (
            node.findtext("{http://purl.org/dc/elements/1.1/}publisher")
            or feed_publisher
        )
        author = node.findtext("author") or node.findtext("{http://www.w3.org/2005/Atom}author/name")
        published = (
            node.findtext("pubDate")
            or node.findtext("published")
            or node.findtext("{http://www.w3.org/2005/Atom}published")
        )
        entries.append(
            FeedEntry(
                title=html.unescape(title).strip(),
                url=link.strip(),
                summary=_strip_markup(summary),
                publisher=_strip_markup(publisher),
                author=_strip_markup(author),
                published_at=_parse_date(published),
            )
        )
    return entries


def _fetch_feed(url: str, timeout: float) -> list[FeedEntry]:
    request = Request(url, headers={"User-Agent": "AI-YouTube-Factory/0.1 RSS reader"})
    with urlopen(request, timeout=timeout) as response:
        return parse_feed(response.read(2_000_000))


class RSSDiscoveryProvider:
    name = "rss"

    def __init__(self, timeout: float = 10.0, retries: int = 2, rate_limit_seconds: float = 0.25):
        self.timeout = timeout
        self.retries = retries
        self.rate_limit_seconds = rate_limit_seconds

    async def discover(self, feeds: list[str], limit: int) -> DiscoveryResult:
        candidates: list[TopicCandidate] = []
        failures: list[str] = []
        for feed in feeds:
            if candidates:
                await asyncio.sleep(self.rate_limit_seconds)
            last_error: Exception | None = None
            for attempt in range(self.retries + 1):
                try:
                    entries = await asyncio.to_thread(_fetch_feed, feed, self.timeout)
                    now = datetime.now(UTC)
                    for entry in entries:
                        if not is_documentary_candidate(entry.title):
                            continue
                        candidates.append(
                            TopicCandidate(
                                title=entry.title,
                                summary=entry.summary,
                                url=entry.url,
                                publisher=entry.publisher,
                                provider=self.name,
                                retrieved_at=now,
                                category=infer_category(entry.title, entry.summary),
                            )
                        )
                    break
                except (HTTPError, URLError, TimeoutError, ET.ParseError, OSError) as exc:
                    last_error = exc
                    if attempt < self.retries:
                        await asyncio.sleep(0.5 * (attempt + 1))
            else:
                failures.append(f"{feed}: {last_error}")
            if len(candidates) >= limit:
                break
        return DiscoveryResult(candidates=candidates[:limit], failures=failures)


def persist_candidates(db: Session, candidates: list[TopicCandidate]) -> tuple[list[Topic], int]:
    persisted: list[Topic] = []
    duplicates = 0
    seen: set[str] = set()
    for candidate in candidates:
        if candidate.dedupe_key in seen:
            duplicates += 1
            continue
        seen.add(candidate.dedupe_key)
        existing = db.scalar(select(Topic).where(Topic.dedupe_key == candidate.dedupe_key))
        if existing is not None:
            duplicates += 1
            continue
        topic = Topic(
            title=candidate.title,
            normalized_title=candidate.normalized_title,
            dedupe_key=candidate.dedupe_key,
            category=candidate.category,
            summary=candidate.summary,
            source_url=candidate.url,
            source_publisher=candidate.publisher,
            source_provider=candidate.provider,
            retrieved_at=candidate.retrieved_at,
        )
        db.add(topic)
        db.flush()
        result = score_topic(
            title=topic.title,
            summary=topic.summary,
            category=topic.category,
            source_url=topic.source_url,
            source_publisher=topic.source_publisher,
        )
        from app.models.topic import TopicScore

        topic.score = TopicScore(
            **result.values,
            final_score=result.final_score,
            rationale=result.rationale,
        )
        db.add(topic.score)
        persisted.append(topic)
    db.commit()
    for topic in persisted:
        db.refresh(topic)
    return persisted, duplicates
