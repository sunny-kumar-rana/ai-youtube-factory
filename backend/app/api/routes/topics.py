# ruff: noqa: B008

from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.research_claim import ResearchClaim
from app.models.research_dossier import ResearchDossier
from app.models.research_source import ResearchSource
from app.models.topic import Topic, TopicScore
from app.schemas.topic import (
    ClaimCreate,
    ClaimResponse,
    ClaimUpdate,
    ResearchDossierResponse,
    ResearchRequest,
    ResearchResponse,
    ResearchSourceResponse,
    TopicCreate,
    TopicDiscoverRequest,
    TopicDiscoverResponse,
    TopicRejectRequest,
    TopicResponse,
    TopicScoreResponse,
)
from app.services.discovery import (
    RSSDiscoveryProvider,
    normalize_title,
    persist_candidates,
)
from app.services.research import collect_research
from app.services.topic_scoring import score_topic

router = APIRouter(prefix="/topics", tags=["Topics"])


def _dedupe_key(title: str) -> str:
    return sha256(normalize_title(title).encode()).hexdigest()


def _topic_or_404(db: Session, topic_id: UUID) -> Topic:
    topic = db.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status_code=404, detail="Topic not found")
    return topic


def _score_topic(topic: Topic) -> TopicScore:
    result = score_topic(
        title=topic.title,
        summary=topic.summary,
        category=topic.category,
        source_url=topic.source_url,
        source_publisher=topic.source_publisher,
    )
    if topic.score is None:
        topic.score = TopicScore(topic=topic)
    for field, value in result.values.items():
        setattr(topic.score, field, value)
    topic.score.final_score = result.final_score
    topic.score.rationale = result.rationale
    topic.score.scored_at = datetime.now(UTC)
    return topic.score


def _claim_response(claim: ResearchClaim) -> ClaimResponse:
    source_ids = [source.id for source in claim.sources]
    warning = (
        "Only one source is linked; independent corroboration is still required."
        if len(source_ids) == 1
        else None
    )
    return ClaimResponse(
        id=claim.id,
        topic_id=claim.topic_id,
        claim_text=claim.claim_text,
        status=claim.status,
        verification_notes=claim.verification_notes,
        source_ids=source_ids,
        source_count=len(source_ids),
        single_source_warning=warning,
        created_at=claim.created_at,
        updated_at=claim.updated_at,
    )


@router.post("", response_model=TopicResponse, status_code=status.HTTP_201_CREATED)
def create_topic(topic_data: TopicCreate, db: Session = Depends(get_db)):
    normalized_title = normalize_title(topic_data.title)
    dedupe_key = _dedupe_key(topic_data.title)
    if db.scalar(select(Topic).where(Topic.dedupe_key == dedupe_key)):
        raise HTTPException(status_code=409, detail="A topic with this title already exists")
    topic = Topic(
        title=topic_data.title.strip(),
        normalized_title=normalized_title,
        dedupe_key=dedupe_key,
        category=topic_data.category,
        summary=topic_data.summary,
        source_url=str(topic_data.source_url) if topic_data.source_url else None,
        source_publisher=topic_data.source_publisher,
        source_provider=topic_data.source_provider,
        retrieved_at=datetime.now(UTC) if topic_data.source_url else None,
    )
    db.add(topic)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A topic with this title already exists") from None
    db.refresh(topic)
    return topic


@router.get("", response_model=list[TopicResponse])
def list_topics(
    topic_status: str | None = None,
    category: str | None = None,
    query: str | None = None,
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
):
    statement = select(Topic).order_by(Topic.created_at.desc()).offset(skip).limit(limit)
    if topic_status:
        statement = statement.where(Topic.status == topic_status)
    if category:
        statement = statement.where(Topic.category == category)
    if query:
        statement = statement.where(Topic.title.ilike(f"%{query}%"))
    return db.scalars(statement).all()


@router.get("/{topic_id}", response_model=TopicResponse)
def get_topic(topic_id: UUID, db: Session = Depends(get_db)):
    return _topic_or_404(db, topic_id)


@router.post("/discover", response_model=TopicDiscoverResponse)
async def discover_topics(request: TopicDiscoverRequest, db: Session = Depends(get_db)):
    feeds = [str(feed) for feed in (request.feeds or settings.DISCOVERY_RSS_FEEDS)]
    if not feeds:
        raise HTTPException(
            status_code=400,
            detail="No RSS feeds configured; provide feeds or set DISCOVERY_RSS_FEEDS",
        )
    result = await RSSDiscoveryProvider().discover(feeds, request.limit)
    topics, duplicates = persist_candidates(db, result.candidates)
    return TopicDiscoverResponse(
        provider="rss",
        discovered=len(topics),
        duplicates=duplicates,
        failures=result.failures,
        topics=topics,
    )


@router.post("/{topic_id}/score", response_model=TopicScoreResponse)
def score_topic_endpoint(topic_id: UUID, db: Session = Depends(get_db)):
    topic = _topic_or_404(db, topic_id)
    score_is_new = topic.score is None
    score = _score_topic(topic)
    if score_is_new:
        db.add(score)
    db.commit()
    db.refresh(score)
    return score


@router.post("/{topic_id}/rescore", response_model=TopicScoreResponse)
def rescore_topic(topic_id: UUID, db: Session = Depends(get_db)):
    return score_topic_endpoint(topic_id, db)


@router.post("/{topic_id}/shortlist", response_model=TopicResponse)
def shortlist_topic(topic_id: UUID, db: Session = Depends(get_db)):
    topic = _topic_or_404(db, topic_id)
    if topic.status != "discovered":
        raise HTTPException(status_code=409, detail="Only discovered topics can be shortlisted")
    topic.status = "shortlisted"
    db.commit()
    db.refresh(topic)
    return topic


@router.post("/{topic_id}/approve", response_model=TopicResponse)
def approve_topic(topic_id: UUID, db: Session = Depends(get_db)):
    topic = _topic_or_404(db, topic_id)
    if topic.status not in {"shortlisted", "researched"}:
        raise HTTPException(
            status_code=409,
            detail="Only shortlisted or researched topics can be approved",
        )
    topic.status = "approved"
    topic.rejection_reason = None
    db.commit()
    db.refresh(topic)
    return topic


@router.post("/{topic_id}/reject", response_model=TopicResponse)
def reject_topic(
    topic_id: UUID,
    request: TopicRejectRequest,
    db: Session = Depends(get_db),
):
    topic = _topic_or_404(db, topic_id)
    if topic.status == "approved":
        raise HTTPException(status_code=409, detail="Approved topics require a new editorial decision")
    topic.status = "rejected"
    topic.rejection_reason = request.reason
    db.commit()
    db.refresh(topic)
    return topic


@router.post("/{topic_id}/research", response_model=ResearchResponse)
async def research_topic(
    topic_id: UUID,
    request: ResearchRequest,
    db: Session = Depends(get_db),
):
    topic = _topic_or_404(db, topic_id)
    if topic.status not in {"shortlisted", "approved", "researching", "researched"}:
        raise HTTPException(status_code=409, detail="Shortlist a topic before researching it")
    feeds = [str(feed) for feed in (request.feeds or settings.RESEARCH_RSS_FEEDS)]
    if not feeds:
        raise HTTPException(
            status_code=400,
            detail="No research RSS feeds configured; provide feeds or set RESEARCH_RSS_FEEDS",
        )
    was_approved = topic.status == "approved"
    if not was_approved:
        topic.status = "researching"
        db.commit()
    result = await collect_research(db, topic, feeds, request.limit)
    dossier = db.scalar(select(ResearchDossier).where(ResearchDossier.topic_id == topic.id))
    return ResearchResponse(
        source_count=len(result.sources),
        failures=result.failures,
        dossier=ResearchDossierResponse.model_validate(dossier),
    )


@router.get("/{topic_id}/sources", response_model=list[ResearchSourceResponse])
def list_topic_sources(topic_id: UUID, db: Session = Depends(get_db)):
    _topic_or_404(db, topic_id)
    return db.scalars(
        select(ResearchSource)
        .where(ResearchSource.topic_id == topic_id)
        .order_by(ResearchSource.retrieved_at.desc())
    ).all()


@router.get("/{topic_id}/dossier", response_model=ResearchDossierResponse)
def get_topic_dossier(topic_id: UUID, db: Session = Depends(get_db)):
    _topic_or_404(db, topic_id)
    dossier = db.scalar(select(ResearchDossier).where(ResearchDossier.topic_id == topic_id))
    if dossier is None:
        raise HTTPException(status_code=404, detail="Research dossier not found")
    return dossier


@router.post("/{topic_id}/claims", response_model=ClaimResponse, status_code=201)
def create_claim(
    topic_id: UUID,
    claim_data: ClaimCreate,
    db: Session = Depends(get_db),
):
    _topic_or_404(db, topic_id)
    sources = []
    if claim_data.source_ids:
        sources = db.scalars(
            select(ResearchSource).where(
                ResearchSource.id.in_(claim_data.source_ids),
                ResearchSource.topic_id == topic_id,
            )
        ).all()
        if len(sources) != len(set(claim_data.source_ids)):
            raise HTTPException(status_code=422, detail="All sources must belong to the topic")
    if claim_data.status in {"supported", "contradicted"} and not sources:
        raise HTTPException(status_code=422, detail="A supported or contradicted claim needs linked sources")
    claim = ResearchClaim(
        topic_id=topic_id,
        claim_text=claim_data.claim_text,
        status=claim_data.status,
        verification_notes=claim_data.verification_notes,
        sources=sources,
    )
    db.add(claim)
    db.commit()
    db.refresh(claim)
    return _claim_response(claim)


@router.get("/{topic_id}/claims", response_model=list[ClaimResponse])
def list_claims(topic_id: UUID, db: Session = Depends(get_db)):
    _topic_or_404(db, topic_id)
    return [_claim_response(claim) for claim in db.scalars(
        select(ResearchClaim)
        .where(ResearchClaim.topic_id == topic_id)
        .order_by(ResearchClaim.created_at)
    ).all()]


@router.patch("/claims/{claim_id}", response_model=ClaimResponse)
def update_claim(
    claim_id: UUID,
    claim_data: ClaimUpdate,
    db: Session = Depends(get_db),
):
    claim = db.get(ResearchClaim, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="Research claim not found")
    updates = claim_data.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No update fields provided")
    if "source_ids" in updates:
        source_ids = updates.pop("source_ids") or []
        sources = db.scalars(
            select(ResearchSource).where(
                ResearchSource.id.in_(source_ids),
                ResearchSource.topic_id == claim.topic_id,
            )
        ).all() if source_ids else []
        if len(sources) != len(set(source_ids)):
            raise HTTPException(status_code=422, detail="All sources must belong to the claim topic")
        claim.sources = sources
    for field, value in updates.items():
        setattr(claim, field, value)
    if claim.status in {"supported", "contradicted"} and not claim.sources:
        raise HTTPException(status_code=422, detail="A supported or contradicted claim needs linked sources")
    db.commit()
    db.refresh(claim)
    return _claim_response(claim)
