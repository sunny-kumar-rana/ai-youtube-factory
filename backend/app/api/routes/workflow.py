"""Production workflow APIs. All records are persisted through SQLAlchemy."""

import math
import re
import subprocess
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from hashlib import sha256
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.approval import Approval
from app.models.asset import Asset
from app.models.episode import Episode
from app.models.media_job import MediaJob
from app.models.project import Project
from app.models.script import Script
from app.models.workflow import (
    ContentProfile,
    EditorialFormat,
    EditorialPlan,
    EvidenceItem,
    GenerationRequest,
    ProviderConfiguration,
    ProductionBudget,
    PublishingPackage,
    QualityEvaluation,
    ResearchDossier,
    ScenePlan,
    ScriptSection,
    TimelineComposition,
    Topic,
)
from app.providers.base import GenerationInput, GenerationOutput, ProviderUnavailableError
from app.providers.ollama import OllamaLanguageModelProvider
from app.providers.registry import build_provider_registry
from app.services.editorial_qc import scene_visual_findings
from app.services.commons_media import import_commons_file, search_commons
from app.services.storage_paths import generate_output_path, resolve_input_path
from app.services.script_writer import create_finished_script
from app.services.technical_qc import technical_findings

router = APIRouter(tags=["Production Workflow"])


class TopicCreate(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    category: str = "general"
    summary: str | None = None
    source_url: str | None = None
    source_publisher: str | None = None


class ProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    subject_tags: list[str] = []
    audience: str = "General audience"
    voice_style: str = "clear documentary"
    language: str = "en"
    policy: dict = {}
    is_default: bool = False


class FormatCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=100, pattern="^[a-z0-9]+(?:-[a-z0-9]+)*$")
    name: str = Field(min_length=1, max_length=150)
    config: dict = {}
    version: int = Field(default=1, ge=1)


class PlanCreate(BaseModel):
    profile_id: UUID
    format_id: UUID
    framing: str = Field(min_length=5)
    promise: str = Field(min_length=5)
    target_duration_seconds: int = Field(default=600, ge=60, le=7200)
    tone: str = "investigative"
    spoiler_policy: str | None = None


class ResearchCreate(BaseModel):
    feeds: list[str] = []
    limit: int = Field(default=12, ge=1, le=40)


class EvidenceCreate(BaseModel):
    kind: str = Field(pattern="^(fact|opinion|claim|source_lead)$")
    text: str = Field(min_length=1, max_length=10000)
    claim_text: str | None = Field(default=None, max_length=2000)
    source_title: str = Field(min_length=1, max_length=300)
    source_url: str = Field(min_length=8, max_length=4000, pattern="^https?://")
    publisher: str | None = Field(default=None, max_length=200)
    reliability: str = Field(default="unassessed", pattern="^(unassessed|primary|high|medium|low|contested)$")
    relation: str = Field(default="supports", pattern="^(supports|refutes|context)$")
    confidence: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)


class EvidenceUpdate(BaseModel):
    kind: str | None = Field(default=None, pattern="^(fact|opinion|claim|source_lead)$")
    claim_text: str | None = Field(default=None, max_length=2000)
    reliability: str | None = Field(default=None, pattern="^(unassessed|primary|high|medium|low|contested)$")
    relation: str | None = Field(default=None, pattern="^(supports|refutes|context)$")
    confidence: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)


class SectionCreate(BaseModel):
    heading: str
    narration: str
    target_seconds: float = Field(default=60, gt=0, le=1800)
    evidence_ids: list[UUID] = []


class SectionUpdate(BaseModel):
    heading: str | None = Field(default=None, min_length=1, max_length=250)
    narration: str | None = Field(default=None, min_length=1)
    target_seconds: float | None = Field(default=None, gt=0, le=1800)
    evidence_ids: list[UUID] | None = None


class SceneCreate(BaseModel):
    position: int = Field(ge=0)
    start_seconds: float = Field(ge=0)
    duration_seconds: float = Field(gt=0, le=600)
    visual_intent: str = Field(min_length=5)
    method: str = Field(default="motion_graphic", pattern="^(motion_graphic|ai_image|ai_video|licensed_footage|original_graphic)$")
    motion: str = Field(default="static", pattern="^(static|slow_zoom_in|slow_zoom_out|pan_left|pan_right)$")
    continuity_key: str | None = None


class SceneUpdate(BaseModel):
    position: int | None = Field(default=None, ge=0)
    start_seconds: float | None = Field(default=None, ge=0)
    duration_seconds: float | None = Field(default=None, gt=0, le=600)
    visual_intent: str | None = Field(default=None, min_length=5)
    method: str | None = Field(default=None, pattern="^(motion_graphic|ai_image|ai_video|licensed_footage|original_graphic)$")
    motion: str | None = Field(default=None, pattern="^(static|slow_zoom_in|slow_zoom_out|pan_left|pan_right)$")
    continuity_key: str | None = None
    selected_asset_id: UUID | None = None


class TimelineCreate(BaseModel):
    manifest: dict


class VisualReview(BaseModel):
    reviewer: str = Field(min_length=1, max_length=150)
    passed: bool
    findings: list[dict] = []


class TechnicalQCInput(BaseModel):
    expected_width: int = 1920
    expected_height: int = 1080
    expected_frame_rate: int = 30


class EditorialQCInput(BaseModel):
    reviewer: str = Field(min_length=1, max_length=150)
    approved: bool
    notes: list[str] = []


class ApprovalInput(BaseModel):
    approver: str = Field(min_length=1, max_length=150)
    confirmed: bool


class GenerationRequestInput(BaseModel):
    scene_id: UUID | None = None
    modality: str = Field(pattern="^(image|video|tts|music|sound_effect)$")
    provider_key: str = Field(min_length=1, max_length=100)
    prompt: str = Field(min_length=1, max_length=10000)
    estimated_cost: float = Field(default=0, ge=0)
    authorized: bool = False


class CommonsImportInput(BaseModel):
    file_title: str = Field(min_length=6, max_length=400, pattern="^File:")


class RegenerationInput(BaseModel):
    prompt: str | None = Field(default=None, min_length=1, max_length=10000)


class PublishingPackageInput(BaseModel):
    timeline_id: UUID | None = None
    title: str = Field(default="Untitled", min_length=1, max_length=250)
    description: str = ""
    tags: list[str] = []


class PublishingPackageUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=250)
    description: str | None = None
    tags: list[str] | None = None


class BudgetUpdate(BaseModel):
    mode: str = Field(pattern="^(zero_cost|hybrid|premium)$")
    limit_amount: float = Field(ge=0)
    max_regenerations: int = Field(default=1, ge=0, le=20)


class ProviderConfigurationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    secret_ref: str | None = Field(default=None, max_length=250, pattern="^[A-Z][A-Z0-9_]{1,99}$")
    terms_url: str | None = Field(default=None, max_length=2000)


class ScriptApprovalInput(BaseModel):
    reviewer: str = Field(min_length=1, max_length=150)
    approved: bool
    comments: str | None = None


class DiscoveryInput(BaseModel):
    feeds: list[str] = []
    feed_categories: dict[str, str] = {}
    limit: int = Field(default=20, ge=1, le=100)


def _element_name(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1].lower()


def _feed_entries(document: bytes, limit: int) -> list[dict[str, str]]:
    """Read RSS 2.x and Atom entries without treating their text as verified."""
    root = ET.fromstring(document)
    entries = []
    for node in root.iter():
        if _element_name(node) not in {"item", "entry"}:
            continue
        title = ""
        link = ""
        summary = ""
        for child in node:
            name = _element_name(child)
            text = " ".join(part.strip() for part in child.itertext() if part.strip()).strip()
            if name == "title":
                title = text
            elif name == "link":
                candidate = child.attrib.get("href", "").strip() or text
                relation = child.attrib.get("rel", "alternate")
                if candidate and relation == "alternate" and not link:
                    link = candidate
            elif name in {"description", "summary", "content", "encoded"} and text and not summary:
                summary = text
        if title and link:
            entries.append({"title": title, "link": link, "summary": summary})
            if len(entries) >= limit:
                break
    return entries


def _claim_contradictions(evidence: list[EvidenceItem]) -> list[dict]:
    grouped: dict[str, list[EvidenceItem]] = {}
    for item in evidence:
        key = re.sub(r"\s+", " ", (item.claim_text or "").strip()).casefold()
        if key:
            grouped.setdefault(key, []).append(item)
    contradictions = []
    for items in grouped.values():
        relations = {item.relation for item in items}
        if "supports" in relations and "refutes" in relations:
            contradictions.append({
                "claim": next(item.claim_text.strip() for item in items if item.claim_text and item.claim_text.strip()),
                "evidence": [{"id": str(item.id), "relation": item.relation, "source_title": item.source_title, "reliability": item.reliability} for item in items],
                "review_required": True,
                "detection_method": "reviewer_linked_claim_with_opposed_source_relations",
            })
    return contradictions


def _format_fit(signals: set[str], config: dict) -> tuple[float, list[str]]:
    tags = {str(tag).casefold() for tag in (config or {}).get("recommendation_tags", []) if str(tag).strip()}
    matches = sorted(signals & tags)
    return (round(len(matches) / len(tags), 3) if tags else 0.0, matches)


def _rank_editorial_formats(topic: Topic, profile: ContentProfile | None, candidates: list[EditorialFormat]) -> list[dict]:
    signals = set(re.findall(r"[a-z0-9]+", f"{topic.title} {topic.category} {topic.summary or ''}".casefold()))
    if profile:
        for tag in profile.subject_tags:
            signals.update(re.findall(r"[a-z0-9]+", str(tag).casefold()))
    recommendations = []
    for item in candidates:
        score, matches = _format_fit(signals, item.config)
        recommendations.append({
            "format": _dump(item),
            "score": score,
            "matched_signals": matches,
            "reason": (f"Configured signals matched: {', '.join(matches)}" if matches else "No configured signal matched; choose manually or add format recommendation tags."),
            "method": "metadata_tag_overlap_heuristic",
        })
    recommendations.sort(key=lambda item: (-item["score"], item["format"]["name"].casefold()))
    return recommendations


def _dump(model):
    return {column.name: getattr(model, column.name) for column in model.__table__.columns}


def _provider_enabled(db: Session, provider_key: str) -> bool:
    configuration = db.scalar(select(ProviderConfiguration).where(ProviderConfiguration.provider_key == provider_key))
    if configuration is not None:
        return configuration.enabled
    # Local speech providers remain enabled by default when available.
    # External providers remain opt-in.
    return provider_key in {"piper", "espeak-ng"}


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:70] or "episode"


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    counts = {}
    for name, model in (("topics", Topic), ("episodes", Episode), ("assets", __import__("app.models.asset", fromlist=["Asset"]).Asset), ("jobs", __import__("app.models.media_job", fromlist=["MediaJob"]).MediaJob)):
        counts[name] = db.scalar(select(func.count()).select_from(model)) or 0
    recent = db.scalars(select(Topic).order_by(Topic.created_at.desc()).limit(8)).all()
    return {"counts": counts, "recent_topics": [_dump(item) for item in recent], "providers": {"paid_calls_enabled": False}}


@router.post("/topics", status_code=201)
def create_topic(payload: TopicCreate, db: Session = Depends(get_db)):
    normalized = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", payload.title.lower())).strip()
    dedupe_key = sha256(normalized.encode()).hexdigest()
    existing = db.scalar(select(Topic).where(Topic.dedupe_key == dedupe_key))
    if existing:
        raise HTTPException(409, detail={"message": "Topic already exists", "topic_id": str(existing.id)})
    topic = Topic(title=payload.title.strip(), normalized_title=normalized, dedupe_key=dedupe_key, category=payload.category, summary=payload.summary, source_url=payload.source_url, source_publisher=payload.source_publisher, intake_kind="manual", score={"curiosity": 0.5, "audience_potential": "estimate_not_analytics", "researchability": 0.5})
    db.add(topic)
    db.commit()
    db.refresh(topic)
    return _dump(topic)


@router.get("/topics")
def list_topics(category: str | None = None, status: str | None = None, skip: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=100), db: Session = Depends(get_db)):
    query = select(Topic).order_by(Topic.created_at.desc()).offset(skip).limit(limit)
    if category:
        query = query.where(Topic.category == category)
    if status:
        query = query.where(Topic.status == status)
    return [_dump(item) for item in db.scalars(query).all()]


@router.post("/topics/discover")
def discover(payload: DiscoveryInput, db: Session = Depends(get_db)):
    feeds = payload.feeds or ["https://www.sciencedaily.com/rss/all.xml", "https://publicdomainreview.org/feed/"]
    discovered = 0
    failures: list[str] = []
    for feed in feeds:
        try:
            request = Request(feed, headers={"User-Agent": "AI-YouTube-Factory/1.0 RSS reader"})
            with urlopen(request, timeout=8) as response:
                document = response.read(1_500_001)
            if len(document) > 1_500_000:
                raise ValueError("Feed exceeds 1.5 MB limit")
            for item in _feed_entries(document, payload.limit):
                title, link, desc = item["title"], item["link"], item["summary"]
                if not title or not link:
                    continue
                normalized = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", title.lower())).strip()
                key = sha256(normalized.encode()).hexdigest()
                if db.scalar(select(Topic.id).where(Topic.dedupe_key == key)):
                    continue
                # Category is supplied as discovery configuration per feed.
                # Subject logic stays data-driven instead of embedding a
                # small fixed list of subject names in the application.
                category = payload.feed_categories.get(feed, "general").strip() or "general"
                db.add(Topic(title=title[:300], normalized_title=normalized, dedupe_key=key, category=category[:100], summary=desc[:5000] or None, source_url=link, intake_kind="rss", score={"curiosity": "not_scored", "audience_potential": "not_available", "competition": "not_measured", "category_source": "configured_feed_category"}))
                discovered += 1
                if discovered >= payload.limit:
                    break
            db.commit()
        except (URLError, TimeoutError, ET.ParseError, OSError, ValueError) as exc:
            db.rollback()
            failures.append(f"{feed}: {type(exc).__name__}")
    return {"discovered": discovered, "failures": failures, "metrics_note": "No YouTube trend/search-volume data is claimed."}


@router.get("/content-profiles")
def list_profiles(db: Session = Depends(get_db)):
    profiles = db.scalars(select(ContentProfile).where(ContentProfile.active.is_(True)).order_by(ContentProfile.name)).all()
    if not profiles:
        profile = ContentProfile(name="General long-form", subject_tags=["general"], audience="Curious general audience", is_default=True, policy={"evidence_required": True})
        db.add(profile)
        db.commit()
        db.refresh(profile)
        profiles = [profile]
    return [_dump(p) for p in profiles]


@router.post("/content-profiles", status_code=201)
def create_profile(payload: ProfileCreate, db: Session = Depends(get_db)):
    profile = ContentProfile(**payload.model_dump())
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return _dump(profile)


@router.get("/editorial-formats")
def formats(db: Session = Depends(get_db)):
    items = db.scalars(select(EditorialFormat).where(EditorialFormat.active.is_(True)).order_by(EditorialFormat.name)).all()
    if not items:
        defaults = [
            ("documentary", "Documentary", {"section_types": ["hook", "context", "investigation", "conclusion"], "evidence_minimum": 1, "recommendation_tags": ["history", "culture", "society", "documentary"]}),
            ("explainer", "Explainer", {"section_types": ["question", "mechanism", "examples", "summary"], "evidence_minimum": 1, "recommendation_tags": ["science", "technology", "engineering", "how"]}),
            ("review", "Dramatic review", {"section_types": ["premise", "craft", "strengths", "limitations", "recommendation"], "opinion_separated": True, "recommendation_tags": ["anime", "entertainment", "film", "series", "story"]}),
            ("pros-cons", "Honest pros and cons", {"section_types": ["criteria", "pros", "cons", "fit"], "opinion_separated": True, "recommendation_tags": ["product", "evaluation", "decision", "tradeoff"]}),
            ("comparison", "Comparison", {"section_types": ["criteria", "option_a", "option_b", "tradeoffs"], "evidence_minimum": 1, "recommendation_tags": ["versus", "comparison", "alternative", "options"]}),
            ("history-investigation", "Historical investigation", {"section_types": ["question", "sources", "competing_accounts", "uncertainty"], "primary_sources_preferred": True, "recommendation_tags": ["history", "historical", "archive", "archaeology"]}),
            ("critical-analysis", "Critical analysis", {"section_types": ["thesis", "evidence", "counterargument", "assessment"], "opinion_separated": True, "recommendation_tags": ["criticism", "analysis", "argument", "debate"]}),
            ("product-evaluation", "Product evaluation", {"section_types": ["criteria", "tests", "results", "limitations", "recommendation"], "disclose_test_method": True, "recommendation_tags": ["product", "device", "tool", "performance"]}),
        ]
        for slug, name, config in defaults:
            item = EditorialFormat(slug=slug, name=name, config=config)
            db.add(item)
        db.commit()
        items = db.scalars(select(EditorialFormat).where(EditorialFormat.active.is_(True)).order_by(EditorialFormat.name)).all()
    return [_dump(item) for item in items]


@router.get("/topics/{topic_id}/editorial-recommendations")
def editorial_recommendations(topic_id: UUID, profile_id: UUID | None = None, db: Session = Depends(get_db)):
    topic = db.get(Topic, topic_id)
    if not topic:
        raise HTTPException(404, "Topic not found")
    profile = db.get(ContentProfile, profile_id) if profile_id else None
    if profile_id and not profile:
        raise HTTPException(404, "Content profile not found")
    candidates = db.scalars(select(EditorialFormat).where(EditorialFormat.active.is_(True))).all()
    if not candidates:
        formats(db)
        candidates = db.scalars(select(EditorialFormat).where(EditorialFormat.active.is_(True))).all()
    recommendations = _rank_editorial_formats(topic, profile, candidates)
    return {"topic_id": str(topic.id), "profile_id": str(profile.id) if profile else None, "recommendations": recommendations, "notice": "Heuristic metadata match; not an AI judgment or audience-performance prediction."}


@router.post("/editorial-formats", status_code=201)
def create_format(payload: FormatCreate, db: Session = Depends(get_db)):
    if db.scalar(select(EditorialFormat.id).where(EditorialFormat.slug == payload.slug, EditorialFormat.version == payload.version)):
        raise HTTPException(409, "Editorial format version already exists")
    item = EditorialFormat(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return _dump(item)


@router.post("/topics/{topic_id}/editorial-plans", status_code=201)
def create_plan(topic_id: UUID, payload: PlanCreate, db: Session = Depends(get_db)):
    topic, profile, fmt = db.get(Topic, topic_id), db.get(ContentProfile, payload.profile_id), db.get(EditorialFormat, payload.format_id)
    if not topic or not profile or not fmt:
        raise HTTPException(404, "Topic, profile or format not found")
    plan = EditorialPlan(topic_id=topic_id, profile_id=profile.id, format_id=fmt.id, framing=payload.framing, promise=payload.promise, target_duration_seconds=payload.target_duration_seconds, tone=payload.tone, spoiler_policy=payload.spoiler_policy, plan_snapshot={"profile": {"name": profile.name, "version": profile.version, "voice_style": profile.voice_style}, "format": {"slug": fmt.slug, "version": fmt.version, "config": fmt.config}})
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return _dump(plan)


@router.post("/editorial-plans/{plan_id}/approve")
def approve_plan(plan_id: UUID, db: Session = Depends(get_db)):
    plan = db.get(EditorialPlan, plan_id)
    if not plan:
        raise HTTPException(404, "Editorial plan not found")
    plan.state = "approved"
    topic = db.get(Topic, plan.topic_id)
    topic.status = "approved"
    db.commit()
    return _dump(plan)


@router.post("/topics/{topic_id}/research")
def research(topic_id: UUID, payload: ResearchCreate, db: Session = Depends(get_db)):
    topic = db.get(Topic, topic_id)
    if not topic:
        raise HTTPException(404, "Topic not found")
    if not payload.feeds:
        raise HTTPException(422, "Provide one or more research RSS feeds")
    version = (db.scalar(select(func.max(ResearchDossier.version)).where(ResearchDossier.topic_id == topic_id)) or 0) + 1
    dossier = ResearchDossier(topic_id=topic_id, version=version, summary="RSS results are source leads; they do not automatically verify claims.")
    db.add(dossier)
    db.flush()
    added = 0
    failures = []
    terms = set(re.findall(r"[a-z]{4,}", topic.title.lower()))
    for feed in payload.feeds:
        try:
            with urlopen(Request(feed, headers={"User-Agent": "AI-YouTube-Factory/1.0 research"}), timeout=8) as response:
                document = response.read(1_500_001)
            if len(document) > 1_500_000:
                raise ValueError("Feed exceeds 1.5 MB limit")
            for item in _feed_entries(document, payload.limit):
                title, url = item["title"], item["link"]
                description = item["summary"]
                if not title or not url or not any(term in f"{title} {description}".lower() for term in terms):
                    continue
                db.add(EvidenceItem(topic_id=topic.id, dossier_id=dossier.id, kind="source_lead", text=description[:4000] or title, source_title=title[:300], source_url=url, publisher=feed, reliability="unassessed", relation="context"))
                added += 1
                if added >= payload.limit:
                    break
        except (URLError, TimeoutError, ET.ParseError, OSError, ValueError) as exc:
            failures.append(f"{feed}: {type(exc).__name__}")
    dossier.open_questions = ["Which claims need primary-source corroboration?", "What evidence contradicts the leading interpretation?"]
    dossier.summary = f"Collected {added} source leads. Each lead is unassessed until reviewed and connected to an explicit claim."
    topic.status = "researched" if added else "researching"
    db.commit()
    return {"dossier": _dump(dossier), "evidence": [_dump(item) for item in db.scalars(select(EvidenceItem).where(EvidenceItem.dossier_id == dossier.id)).all()], "contradictions": [], "failures": failures}


@router.get("/topics/{topic_id}/research")
def get_research(topic_id: UUID, db: Session = Depends(get_db)):
    if not db.get(Topic, topic_id):
        raise HTTPException(404, "Topic not found")
    dossiers = db.scalars(select(ResearchDossier).where(ResearchDossier.topic_id == topic_id).order_by(ResearchDossier.version.desc())).all()
    evidence = db.scalars(select(EvidenceItem).where(EvidenceItem.topic_id == topic_id).order_by(EvidenceItem.created_at.desc())).all()
    return {"dossiers": [_dump(d) for d in dossiers], "evidence": [_dump(item) for item in evidence], "contradictions": _claim_contradictions(evidence)}


@router.post("/topics/{topic_id}/evidence", status_code=201)
def add_evidence(topic_id: UUID, payload: EvidenceCreate, db: Session = Depends(get_db)):
    topic = db.get(Topic, topic_id)
    if not topic:
        raise HTTPException(404, "Topic not found")
    dossier = db.scalar(select(ResearchDossier).where(ResearchDossier.topic_id == topic_id).order_by(ResearchDossier.version.desc()))
    if not dossier:
        raise HTTPException(409, "Create a research dossier before recording evidence")
    item = EvidenceItem(topic_id=topic_id, dossier_id=dossier.id, **payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return _dump(item)


@router.patch("/evidence/{evidence_id}")
def update_evidence(evidence_id: UUID, payload: EvidenceUpdate, db: Session = Depends(get_db)):
    item = db.get(EvidenceItem, evidence_id)
    if not item:
        raise HTTPException(404, "Evidence record not found")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(400, "No evidence assessment fields supplied")
    for key, value in updates.items():
        if value is None and key != "claim_text":
            raise HTTPException(422, "Evidence assessment fields cannot be null")
        if key == "claim_text" and isinstance(value, str):
            value = value.strip() or None
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return _dump(item)


@router.post("/topics/{topic_id}/episodes", status_code=201)
def create_episode_from_topic(topic_id: UUID, db: Session = Depends(get_db)):
    topic = db.get(Topic, topic_id)
    if not topic:
        raise HTTPException(404, "Topic not found")
    plan = db.scalar(select(EditorialPlan).where(EditorialPlan.topic_id == topic_id, EditorialPlan.state == "approved").order_by(EditorialPlan.created_at.desc()))
    if not plan:
        raise HTTPException(409, "Approve an editorial plan first")
    project = db.scalar(select(Project).where(Project.status == "active").order_by(Project.created_at).limit(1))
    if not project:
        raise HTTPException(409, "Create an active project before production")
    slug = _slugify(topic.title)
    if db.scalar(select(Episode.id).where(Episode.slug == slug)):
        slug = f"{slug}-{str(topic.id)[:8]}"
    episode = Episode(project_id=project.id, editorial_plan_id=plan.id, title=topic.title[:250], slug=slug, synopsis=plan.promise, target_duration_seconds=plan.target_duration_seconds, status="idea")
    db.add(episode)
    db.flush()
    budget = ProductionBudget(episode_id=episode.id, mode="zero_cost", currency="USD", limit_amount=0)
    db.add(budget)
    db.commit()
    db.refresh(episode)
    return _dump(episode)


@router.post("/episodes/{episode_id}/generate-script", status_code=201)
def generate_script_draft(episode_id: UUID, db: Session = Depends(get_db)):
    episode = db.get(Episode, episode_id)
    if not episode:
        raise HTTPException(404, "Episode not found")
    current = db.scalar(select(func.max(Script.version)).where(Script.episode_id == episode_id)) or 0
    latest_topic = db.scalar(select(Topic).where(Topic.title == episode.title))
    title = episode.title
    summary = latest_topic.summary if latest_topic else episode.synopsis or ""
    content = f"# {title}\n\n## Opening question\nWhat is the most surprising, well-supported question behind {title}?\n\n## Context\n{summary or 'Establish the context using reviewed research and cite the source for each factual claim.'}\n\n## Investigation\nPresent the strongest evidence, distinguish sourced facts from interpretation, and show where reliable sources disagree.\n\n## What remains uncertain\nState what the available evidence cannot establish. Do not convert a hypothesis into a fact.\n\n## Conclusion\nAnswer the opening question as far as the evidence allows and explain what further evidence could change the conclusion.\n"
    script = Script(episode_id=episode_id, version=current + 1, title=title, content=content, status="draft")
    db.add(script)
    db.commit()
    db.refresh(script)
    return {"id": str(script.id), "episode_id": str(script.episode_id), "version": script.version, "title": script.title, "content": script.content, "status": script.status, "generation_kind": "local_template_draft_requires_human_edit", "created_at": script.created_at}


@router.get("/script-generation/provider")
def script_generation_provider():
    provider = OllamaLanguageModelProvider()
    available, reason = provider.available()
    return {"provider": provider.key, "available": available, "unavailable_reason": reason, "model": settings.OLLAMA_MODEL or None, "estimated_api_cost": 0, "paid_calls_enabled": False, "model_download_attempted": False}


@router.post("/episodes/{episode_id}/generate-ai-script", status_code=201)
def generate_ai_script(episode_id: UUID, db: Session = Depends(get_db)):
    episode = db.get(Episode, episode_id)
    if not episode:
        raise HTTPException(404, "Episode not found")
    plan = db.get(EditorialPlan, episode.editorial_plan_id) if episode.editorial_plan_id else None
    if not plan or plan.state != "approved":
        raise HTTPException(409, "An approved editorial plan is required")
    profile = db.get(ContentProfile, plan.profile_id)
    editorial_format = db.get(EditorialFormat, plan.format_id)
    if not profile or not editorial_format:
        raise HTTPException(409, "The approved plan's content profile or format is missing")
    evidence = db.scalars(select(EvidenceItem).where(EvidenceItem.topic_id == plan.topic_id).order_by(EvidenceItem.created_at)).all()
    assessed_evidence = [item for item in evidence if item.kind in {"fact", "opinion", "claim"} and item.reliability != "unassessed"]
    if not assessed_evidence:
        raise HTTPException(409, "Assess at least one research record as a fact, opinion or claim before generating a finished sourced script")
    current = db.scalar(select(func.max(Script.version)).where(Script.episode_id == episode_id)) or 0
    try:
        draft = create_finished_script(
            title=episode.title,
            synopsis=episode.synopsis or "",
            target_duration_seconds=episode.target_duration_seconds,
            plan={"framing": plan.framing, "promise": plan.promise, "tone": plan.tone, "spoiler_policy": plan.spoiler_policy},
            profile={"audience": profile.audience, "voice_style": profile.voice_style},
            editorial_format={"name": editorial_format.name, "config": editorial_format.config},
            evidence=[_dump(item) for item in evidence],
        )
    except ProviderUnavailableError as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(502, str(exc)) from exc
    script = Script(episode_id=episode_id, version=current + 1, title=episode.title, content=draft["content"], status="draft")
    db.add(script)
    db.commit()
    db.refresh(script)
    return {"id": str(script.id), "episode_id": str(script.episode_id), "version": script.version, "title": script.title, "content": script.content, "status": script.status, "generation_kind": "ollama_local_finished_script", "generation": {key: value for key, value in draft.items() if key != "content"}, "created_at": script.created_at}


@router.post("/scripts/{script_id}/sections", status_code=201)
def add_section(script_id: UUID, payload: SectionCreate, db: Session = Depends(get_db)):
    script = db.get(Script, script_id)
    if not script:
        raise HTTPException(404, "Script not found")
    if script.status != "draft":
        raise HTTPException(409, "Only draft scripts can be structured")
    if payload.evidence_ids:
        episode = db.get(Episode, script.episode_id)
        plan = db.get(EditorialPlan, episode.editorial_plan_id) if episode and episode.editorial_plan_id else None
        if not plan:
            raise HTTPException(409, "Script episode has no linked research topic")
        matching = db.scalars(select(EvidenceItem.id).where(
            EvidenceItem.id.in_(payload.evidence_ids),
            EvidenceItem.topic_id == plan.topic_id,
        )).all()
        if len(set(matching)) != len(set(payload.evidence_ids)):
            raise HTTPException(409, "Every citation must belong to this episode's research topic")
    position = (db.scalar(select(func.max(ScriptSection.position)).where(ScriptSection.script_id == script_id)) or -1) + 1
    section = ScriptSection(script_id=script_id, position=position, **payload.model_dump())
    db.add(section)
    db.commit()
    db.refresh(section)
    return _dump(section)


@router.patch("/script-sections/{section_id}")
def update_section(section_id: UUID, payload: SectionUpdate, db: Session = Depends(get_db)):
    section = db.get(ScriptSection, section_id)
    if not section:
        raise HTTPException(404, "Script section not found")
    script = db.get(Script, section.script_id)
    if not script or script.status != "draft":
        raise HTTPException(409, "Only sections in a draft script can be edited")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(400, "No script section fields supplied")
    if any(value is None for value in updates.values()):
        raise HTTPException(422, "Script section fields cannot be null")
    if "evidence_ids" in updates and updates["evidence_ids"]:
        episode = db.get(Episode, script.episode_id)
        plan = db.get(EditorialPlan, episode.editorial_plan_id) if episode and episode.editorial_plan_id else None
        if not plan:
            raise HTTPException(409, "Script episode has no linked research topic")
        matching = db.scalars(select(EvidenceItem.id).where(
            EvidenceItem.id.in_(updates["evidence_ids"]),
            EvidenceItem.topic_id == plan.topic_id,
        )).all()
        if len(set(matching)) != len(set(updates["evidence_ids"])):
            raise HTTPException(409, "Every citation must belong to this episode's research topic")
    for key, value in updates.items():
        setattr(section, key, value)
    db.commit()
    db.refresh(section)
    return _dump(section)


@router.post("/scripts/{script_id}/human-review")
def review_script(script_id: UUID, payload: ScriptApprovalInput, db: Session = Depends(get_db)):
    script = db.get(Script, script_id)
    if not script:
        raise HTTPException(404, "Script not found")
    if script.status != "draft":
        raise HTTPException(409, "Only a draft script can receive its first decision")
    script.status = "approved" if payload.approved else "rejected"
    approval = Approval(episode_id=script.episode_id, script_id=script.id, stage="script", decision=script.status, reviewer=payload.reviewer, comments=payload.comments, decided_at=datetime.now(UTC))
    db.add(approval)
    db.commit()
    return {"script_id": str(script.id), "status": script.status, "approval": _dump(approval)}


@router.get("/scripts/{script_id}/sections")
def sections(script_id: UUID, db: Session = Depends(get_db)):
    return [_dump(s) for s in db.scalars(select(ScriptSection).where(ScriptSection.script_id == script_id).order_by(ScriptSection.position)).all()]


@router.post("/scripts/{script_id}/scenes", status_code=201)
def add_scene(script_id: UUID, payload: SceneCreate, db: Session = Depends(get_db)):
    if not db.get(Script, script_id):
        raise HTTPException(404, "Script not found")
    scene = ScenePlan(script_id=script_id, **payload.model_dump())
    db.add(scene)
    db.commit()
    db.refresh(scene)
    return _dump(scene)


@router.get("/scripts/{script_id}/scenes")
def scenes(script_id: UUID, db: Session = Depends(get_db)):
    return [_dump(s) for s in db.scalars(select(ScenePlan).where(ScenePlan.script_id == script_id).order_by(ScenePlan.position)).all()]


@router.patch("/scenes/{scene_id}")
def update_scene(scene_id: UUID, payload: SceneUpdate, db: Session = Depends(get_db)):
    scene = db.get(ScenePlan, scene_id)
    if not scene:
        raise HTTPException(404, "Scene not found")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(400, "No scene fields supplied")
    if any(value is None for key, value in updates.items() if key != "selected_asset_id"):
        raise HTTPException(422, "Scene fields cannot be null")
    if "selected_asset_id" in updates and updates["selected_asset_id"] is not None:
        asset = db.get(Asset, updates["selected_asset_id"])
        script = db.get(Script, scene.script_id)
        if not asset or not script or asset.episode_id != script.episode_id:
            raise HTTPException(409, "Selected asset must belong to the scene's episode")
    for key, value in updates.items():
        setattr(scene, key, value)
    db.commit()
    db.refresh(scene)
    return _dump(scene)


@router.post("/episodes/{episode_id}/timeline-from-scenes", status_code=201)
def create_timeline_from_scenes(episode_id: UUID, db: Session = Depends(get_db)):
    episode = db.get(Episode, episode_id)
    if not episode:
        raise HTTPException(404, "Episode not found")
    scripts = db.scalars(select(Script).where(Script.episode_id == episode_id).order_by(Script.version.desc())).all()
    script = scripts[0] if scripts and scripts[0].status == "approved" else None
    if not script:
        raise HTTPException(409, "The latest script must be approved before timeline assembly")
    scene_rows = db.scalars(select(ScenePlan).where(ScenePlan.script_id == script.id).order_by(ScenePlan.position)).all()
    if not scene_rows:
        raise HTTPException(409, "Create scene plans before assembling a timeline")
    video_clips = []
    for scene in scene_rows:
        asset = db.get(Asset, scene.selected_asset_id) if scene.selected_asset_id else None
        if not asset or not asset.storage_path or asset.status != "ready" or asset.license_status not in {"verified", "not_applicable"}:
            raise HTTPException(409, detail={"message": "Every planned scene needs a ready asset with reviewed licensing", "scene_id": str(scene.id)})
        if asset.asset_type not in {"image", "map", "diagram", "footage", "motion_graphic", "final_video"}:
            raise HTTPException(409, detail={"message": "Selected asset is not visual media", "scene_id": str(scene.id)})
        transition_in = min(0.5, scene.start_seconds, scene.duration_seconds / 2) if scene.position else 0
        video_clips.append({
            "start": scene.start_seconds - transition_in,
            "duration": scene.duration_seconds + transition_in,
            "path": asset.storage_path,
            "motion": scene.motion,
            "fade_in_seconds": transition_in,
        })
    timeline_duration = max(scene.start_seconds + scene.duration_seconds for scene in scene_rows)
    narration_asset = db.scalar(select(Asset).where(Asset.episode_id == episode_id, Asset.asset_type == "narration", Asset.status == "ready").order_by(Asset.created_at.desc()))
    tracks = [{"type": "video", "clips": video_clips}]
    if narration_asset and narration_asset.storage_path:
        tracks.append({"type": "narration", "clips": [{"start": 0, "duration": timeline_duration, "path": narration_asset.storage_path}]})
    manifest = {"width": 1920, "height": 1080, "frame_rate": 30, "tracks": tracks}
    errors = _validate_timeline(manifest)
    if errors:
        raise HTTPException(409, detail={"message": "Generated timeline is invalid", "findings": errors})
    revision = (db.scalar(select(func.max(TimelineComposition.revision)).where(TimelineComposition.episode_id == episode_id)) or 0) + 1
    timeline = TimelineComposition(episode_id=episode_id, revision=revision, manifest=manifest)
    db.add(timeline)
    db.commit()
    db.refresh(timeline)
    return _dump(timeline)


@router.post("/episodes/{episode_id}/timelines", status_code=201)
def create_timeline(episode_id: UUID, payload: TimelineCreate, db: Session = Depends(get_db)):
    if not db.get(Episode, episode_id):
        raise HTTPException(404, "Episode not found")
    manifest = payload.manifest
    errors = _validate_timeline(manifest)
    if errors:
        raise HTTPException(422, detail={"errors": errors})
    revision = (db.scalar(select(func.max(TimelineComposition.revision)).where(TimelineComposition.episode_id == episode_id)) or 0) + 1
    timeline = TimelineComposition(episode_id=episode_id, revision=revision, manifest=manifest)
    db.add(timeline)
    db.commit()
    db.refresh(timeline)
    return _dump(timeline)


@router.get("/episodes/{episode_id}/timelines")
def list_timelines(episode_id: UUID, skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    if not db.get(Episode, episode_id):
        raise HTTPException(404, "Episode not found")
    items = db.scalars(select(TimelineComposition).where(TimelineComposition.episode_id == episode_id).order_by(TimelineComposition.revision.desc()).offset(skip).limit(limit)).all()
    return [_dump(item) for item in items]


def _validate_timeline(manifest: dict) -> list[str]:
    errors = []
    timeline_duration = 0.0
    if manifest.get("width") != 1920 or manifest.get("height") != 1080:
        errors.append("Output canvas must be 1920x1080")
    if manifest.get("frame_rate") != 30:
        errors.append("Output frame rate must be 30")
    tracks = manifest.get("tracks")
    if not isinstance(tracks, list) or not tracks:
        errors.append("At least one timeline track is required")
        return errors
    valid_types = {"video", "audio", "narration", "music", "sfx", "overlay", "subtitle"}
    for index, track in enumerate(tracks):
        if not isinstance(track, dict):
            errors.append(f"Track {index} must be an object")
            continue
        track_type = track.get("type")
        if not isinstance(track_type, str) or track_type not in valid_types:
            errors.append(f"Track {index} has unsupported type")
            continue
        if not isinstance(track.get("clips"), list):
            errors.append(f"Track {index} clips must be a list")
            continue
        for clip in track["clips"]:
            if not isinstance(clip, dict):
                errors.append(f"Track {index} clip must be an object")
                continue
            start, duration = clip.get("start"), clip.get("duration")
            valid_start = isinstance(start, (int, float)) and not isinstance(start, bool) and math.isfinite(start) and start >= 0
            valid_duration = isinstance(duration, (int, float)) and not isinstance(duration, bool) and math.isfinite(duration) and duration > 0
            if not valid_start or not valid_duration:
                errors.append(f"Track {index} has invalid clip timing")
            else:
                timeline_duration = max(timeline_duration, start + duration)
            if track_type in {"video", "overlay", "audio", "narration", "music", "sfx"} and (not isinstance(clip.get("path"), str) or not clip["path"].strip()):
                errors.append(f"Track {index} clip is missing a relative storage path")
            if track_type == "subtitle" and not str(clip.get("text", "")).strip():
                errors.append(f"Track {index} subtitle text is empty")
            motion = clip.get("motion", "static")
            if not isinstance(motion, str) or motion not in {"static", "slow_zoom_in", "slow_zoom_out", "pan_left", "pan_right"}:
                errors.append(f"Track {index} clip has an unsupported camera movement")
            for field in ("media_in", "gain", "transition_seconds", "x", "y"):
                value = clip.get(field)
                if field in clip and value is None:
                    errors.append(f"Track {index} clip has an invalid {field}")
                elif value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value)):
                    errors.append(f"Track {index} clip has an invalid {field}")
                elif value is not None and field == "media_in" and value < 0:
                    errors.append(f"Track {index} clip has a negative media_in")
                elif value is not None and field == "gain" and not 0 <= value <= 4:
                    errors.append(f"Track {index} clip gain must be between 0 and 4")
                elif value is not None and field == "transition_seconds" and value < 0:
                    errors.append(f"Track {index} clip has a negative transition")
            for field in ("fade_in_seconds", "fade_out_seconds", "brightness", "contrast", "saturation"):
                value = clip.get(field)
                if field in clip and value is None:
                    errors.append(f"Track {index} clip has an invalid {field}")
                elif value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value)):
                    errors.append(f"Track {index} clip has an invalid {field}")
                elif value is not None and field in {"fade_in_seconds", "fade_out_seconds"} and not 0 <= value <= 30:
                    errors.append(f"Track {index} {field} must be between 0 and 30 seconds")
                elif value is not None and field == "brightness" and not -1 <= value <= 1:
                    errors.append(f"Track {index} brightness must be between -1 and 1")
                elif value is not None and field == "contrast" and not 0 <= value <= 2:
                    errors.append(f"Track {index} contrast must be between 0 and 2")
                elif value is not None and field == "saturation" and not 0 <= value <= 3:
                    errors.append(f"Track {index} saturation must be between 0 and 3")
        ducking = track.get("ducking")
        if ducking is not None:
            if track_type != "music" or not isinstance(ducking, dict):
                errors.append(f"Track {index} ducking must be an object on a music track")
            else:
                if not isinstance(ducking.get("enabled", True), bool):
                    errors.append(f"Track {index} ducking enabled must be boolean")
                for field, low, high in (("threshold", 0.001, 1), ("ratio", 1, 20), ("attack_ms", 1, 5000), ("release_ms", 1, 10000)):
                    value = ducking.get(field)
                    if field in ducking and (value is None or not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or not low <= value <= high):
                        errors.append(f"Track {index} ducking {field} must be between {low} and {high}")
                has_narration_clips = any(isinstance(candidate, dict) and candidate.get("type") == "narration" and isinstance(candidate.get("clips"), list) and candidate["clips"] for candidate in tracks)
                if ducking.get("enabled", True) and not has_narration_clips:
                    errors.append(f"Track {index} music ducking requires narration clips")
    if timeline_duration > 4 * 3600:
        errors.append("Timeline duration cannot exceed 4 hours")
    return errors


@router.get("/timelines/{timeline_id}")
def get_timeline(timeline_id: UUID, db: Session = Depends(get_db)):
    timeline = db.get(TimelineComposition, timeline_id)
    if not timeline:
        raise HTTPException(404, "Timeline not found")
    return _dump(timeline)


@router.get("/timelines/{timeline_id}/quality-evaluations")
def list_quality_evaluations(timeline_id: UUID, db: Session = Depends(get_db)):
    if not db.get(TimelineComposition, timeline_id):
        raise HTTPException(404, "Timeline not found")
    items = db.scalars(select(QualityEvaluation).where(QualityEvaluation.timeline_id == timeline_id).order_by(QualityEvaluation.created_at.desc())).all()
    return [_dump(item) for item in items]


@router.post("/timelines/{timeline_id}/validate")
def validate_timeline(timeline_id: UUID, db: Session = Depends(get_db)):
    timeline = db.get(TimelineComposition, timeline_id)
    if not timeline:
        raise HTTPException(404, "Timeline not found")
    errors = _validate_timeline(timeline.manifest)
    return {"passed": not errors, "findings": errors}


@router.post("/timelines/{timeline_id}/render-jobs", status_code=202)
def render_timeline_job(timeline_id: UUID, db: Session = Depends(get_db)):
    timeline = db.get(TimelineComposition, timeline_id)
    if not timeline:
        raise HTTPException(404, "Timeline not found")
    prior_jobs = db.scalars(select(MediaJob).where(MediaJob.episode_id == timeline.episode_id, MediaJob.job_type == "timeline_render").order_by(MediaJob.created_at.desc())).all()
    prior = next((job for job in prior_jobs if (job.config or {}).get("timeline_id") == str(timeline.id)), None)
    if prior and prior.status in {"queued", "running"}:
        return {"job_id": str(prior.id), "asset_id": str(prior.asset_id) if prior.asset_id else None, "status": prior.status, "output_path": prior.output_path, "idempotent_reuse": True}
    if prior and prior.status == "completed":
        raise HTTPException(409, "This timeline revision is already rendered; create a new revision to render changes")
    errors = _validate_timeline(timeline.manifest)
    if errors:
        raise HTTPException(409, detail={"message": "Timeline validation failed", "findings": errors})
    media_paths = {
        clip["path"]
        for track in timeline.manifest["tracks"]
        if track.get("type") != "subtitle"
        for clip in track.get("clips", [])
    }
    for relative_path in media_paths:
        asset = db.scalar(select(Asset).where(
            Asset.episode_id == timeline.episode_id,
            Asset.storage_path == relative_path,
            Asset.status == "ready",
            Asset.license_status.in_(("verified", "not_applicable")),
        ))
        if not asset:
            raise HTTPException(409, detail={"message": "Every timeline input must be a ready asset with verified or not-applicable licensing", "path": relative_path})
        try:
            resolve_input_path(relative_path)
        except (OSError, ValueError) as exc:
            raise HTTPException(409, detail={"message": "Timeline input file is missing or unsafe", "path": relative_path}) from exc
    job = MediaJob(id=uuid4(), episode_id=timeline.episode_id, asset_id=None, job_type="timeline_render", priority="normal", input_path=None, config={"manifest": timeline.manifest, "timeline_id": str(timeline.id), "preset": "medium"})
    try:
        job.output_path = generate_output_path(job.id, job.job_type, job.config)
    except (ValueError, FileExistsError) as exc:
        raise HTTPException(422, str(exc)) from exc
    render_asset = Asset(episode_id=timeline.episode_id, name=f"Timeline render r{timeline.revision}", asset_type="final_video", storage_path=job.output_path, status="pending", license_status="unverified")
    db.add(render_asset)
    db.flush()
    job.asset_id = render_asset.id
    timeline.render_asset_id = render_asset.id
    timeline.status = "render_queued"
    db.add(job)
    db.commit()
    db.refresh(job)
    return {"job_id": str(job.id), "asset_id": str(render_asset.id), "status": job.status, "output_path": job.output_path}


@router.post("/timelines/{timeline_id}/workflow-check")
def workflow_check(timeline_id: UUID, db: Session = Depends(get_db)):
    timeline = db.get(TimelineComposition, timeline_id)
    if not timeline:
        raise HTTPException(404, "Timeline not found")
    scenes = db.scalars(select(ScenePlan).join(Script, ScenePlan.script_id == Script.id).where(Script.episode_id == timeline.episode_id)).all()
    findings = []
    if not scenes:
        findings.append("No structured scenes are linked to this episode")
    if any(not s.visual_intent.strip() for s in scenes):
        findings.append("A scene has no visual intent")
    evaluation = QualityEvaluation(episode_id=timeline.episode_id, timeline_id=timeline.id, kind="workflow", passed=not findings, findings=findings)
    db.add(evaluation)
    db.commit()
    return _dump(evaluation)


@router.post("/timelines/{timeline_id}/visual-review")
def visual_review(timeline_id: UUID, payload: VisualReview, db: Session = Depends(get_db)):
    timeline = db.get(TimelineComposition, timeline_id)
    if not timeline or not timeline.render_asset_id:
        raise HTTPException(409, "Timeline must have a completed render before visual review")
    asset = db.get(Asset, timeline.render_asset_id)
    if not asset or asset.status != "ready":
        raise HTTPException(409, "Timeline render has not completed")
    if payload.passed:
        technical_passed = db.scalar(select(QualityEvaluation.id).where(
            QualityEvaluation.timeline_id == timeline.id,
            QualityEvaluation.kind == "technical",
            QualityEvaluation.passed.is_(True),
        ))
        if not technical_passed:
            raise HTTPException(409, "Technical QC must pass before human visual approval")
        editorial_passed = db.scalar(select(QualityEvaluation.id).where(
            QualityEvaluation.timeline_id == timeline.id,
            QualityEvaluation.kind == "editorial",
            QualityEvaluation.passed.is_(True),
        ))
        if not editorial_passed:
            raise HTTPException(409, "Editorial QC must pass before human visual approval")
    evaluation = QualityEvaluation(episode_id=timeline.episode_id, timeline_id=timeline.id, kind="visual", passed=payload.passed, findings=payload.findings, reviewer=payload.reviewer)
    db.add(evaluation)
    timeline.status = "visual_reviewed" if payload.passed else "changes_requested"
    db.commit()
    return _dump(evaluation)


@router.post("/timelines/{timeline_id}/technical-qc")
def technical_qc(timeline_id: UUID, payload: TechnicalQCInput, db: Session = Depends(get_db)):
    timeline = db.get(TimelineComposition, timeline_id)
    if not timeline or not timeline.render_asset_id:
        raise HTTPException(409, "Timeline must have a render before technical QC")
    asset = db.get(Asset, timeline.render_asset_id)
    if not asset or asset.status != "ready":
        raise HTTPException(409, "Timeline render has not completed")
    try:
        path = resolve_input_path(asset.storage_path)
        info, findings, passed = technical_findings(path, timeline.manifest, payload.expected_width, payload.expected_height, payload.expected_frame_rate)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
        findings = [{"check": "render_integrity", "passed": False, "severity": "blocking", "detail": type(exc).__name__}]
        info = {"streams": [], "format": {}}
        passed = False
        path = None
    evaluation = QualityEvaluation(episode_id=timeline.episode_id, timeline_id=timeline.id, kind="technical", passed=passed, findings=findings)
    db.add(evaluation)
    if passed:
        timeline.status = "technical_qc_passed"
    db.commit()
    db.refresh(evaluation)
    return {**_dump(evaluation), "probe": {"duration_seconds": info.get("format", {}).get("duration"), "size_bytes": path.stat().st_size if path and path.is_file() else None}}


@router.post("/timelines/{timeline_id}/editorial-qc")
def editorial_qc(timeline_id: UUID, payload: EditorialQCInput, db: Session = Depends(get_db)):
    timeline = db.get(TimelineComposition, timeline_id)
    if not timeline:
        raise HTTPException(404, "Timeline not found")
    findings: list[dict] = []
    scripts = db.scalars(select(Script).where(Script.episode_id == timeline.episode_id).order_by(Script.version.desc())).all()
    latest_script = scripts[0] if scripts else None
    approved_script = latest_script if latest_script and latest_script.status == "approved" else None
    if not approved_script:
        findings.append({"check": "approved_script", "passed": False, "severity": "blocking", "detail": "No human-approved script exists"})
    else:
        findings.append({"check": "approved_script", "passed": True, "severity": "info"})
        episode = db.get(Episode, timeline.episode_id)
        word_count = len(re.findall(r"\b[\w'-]+\b", approved_script.content))
        target_words = round((episode.target_duration_seconds / 60) * 120) if episode else None
        minimum_words = round(target_words * 0.6) if target_words else 0
        findings.append({
            "check": "script_runtime_completeness",
            "passed": word_count >= minimum_words,
            "severity": "review",
            "word_count": word_count,
            "target_words_at_120_wpm": target_words,
            "review_threshold_words": minimum_words,
            "detail": "Approximate word-count heuristic; verify narration duration from audio.",
        })
    scenes = db.scalars(select(ScenePlan).where(ScenePlan.script_id == approved_script.id)).all() if approved_script else []
    findings.append({"check": "scene_plan_exists", "passed": bool(scenes), "severity": "blocking" if not scenes else "info", "planned_scenes": len(scenes)})
    tracks = timeline.manifest.get("tracks", [])
    visual_clips = [clip for track in tracks if track.get("type") in {"video", "overlay"} for clip in track.get("clips", [])]
    narration_clips = [clip for track in tracks if track.get("type") == "narration" for clip in track.get("clips", [])]
    scene_records = []
    for scene in scenes:
        selected_asset = db.get(Asset, scene.selected_asset_id) if scene.selected_asset_id else None
        scene_records.append({
            "position": scene.position,
            "start_seconds": scene.start_seconds,
            "duration_seconds": scene.duration_seconds,
            "selected_asset_path": selected_asset.storage_path if selected_asset else None,
        })
    findings.append({"check": "visual_media_present", "passed": bool(visual_clips), "severity": "blocking" if not visual_clips else "info", "clip_count": len(visual_clips)})
    findings.extend(scene_visual_findings(scene_records, tracks))
    if not narration_clips:
        findings.append({"check": "narration_coverage", "passed": False, "severity": "blocking", "detail": "Timeline has no narration track"})
    else:
        findings.append({"check": "narration_coverage", "passed": True, "clip_count": len(narration_clips)})
    path_counts: dict[str, int] = {}
    for clip in visual_clips:
        path = str(clip.get("path", ""))
        if path:
            path_counts[path] = path_counts.get(path, 0) + 1
    repeated = [path for path, count in path_counts.items() if count >= 3]
    if repeated:
        findings.append({"check": "visual_repetition", "passed": False, "severity": "review", "paths": repeated})
    if approved_script:
        sections = db.scalars(select(ScriptSection).where(ScriptSection.script_id == approved_script.id)).all()
        uncited = [section.heading for section in sections if not section.evidence_ids]
        if uncited:
            findings.append({"check": "research_traceability", "passed": False, "severity": "review", "sections_without_evidence_links": uncited})
    findings.append({"check": "human_editorial_review", "passed": payload.approved, "severity": "blocking" if not payload.approved else "info", "reviewer": payload.reviewer, "notes": payload.notes})
    passed = all(item["passed"] or item.get("severity") == "review" for item in findings)
    evaluation = QualityEvaluation(episode_id=timeline.episode_id, timeline_id=timeline.id, kind="editorial", passed=passed, findings=findings, reviewer=payload.reviewer)
    db.add(evaluation)
    db.commit()
    db.refresh(evaluation)
    return _dump(evaluation)


@router.get("/providers")
def providers(db: Session = Depends(get_db)):
    items = build_provider_registry().discover()
    configurations = {item.provider_key: item for item in db.scalars(select(ProviderConfiguration)).all()}
    for item in items:
        item["paid_calls_enabled"] = False
        item["status"] = "available" if item["available"] else "adapter_or_local_configuration_required"
        configuration = configurations.get(item["key"])
        item["configuration"] = {
            "enabled": configuration.enabled if configuration else bool(item["key"] in {"piper", "espeak-ng"} and item["available"]),
            "secret_ref": configuration.secret_ref if configuration else None,
            "terms_url": configuration.terms_url if configuration else None,
            "stored": configuration is not None,
        }
    return {"providers": items}


@router.put("/providers/{provider_key}/configuration")
def configure_provider(provider_key: str, payload: ProviderConfigurationInput, db: Session = Depends(get_db)):
    try:
        provider = build_provider_registry().get(provider_key)
    except ProviderUnavailableError as exc:
        raise HTTPException(404, "Provider is not registered") from exc
    if payload.terms_url:
        parsed = urlparse(payload.terms_url)
        if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
            raise HTTPException(422, "Provider terms URL must use HTTPS")
    if provider.key in {"piper", "espeak-ng"} and payload.secret_ref:
        raise HTTPException(422, "Local speech providers do not use a secret reference")
    configuration = db.scalar(select(ProviderConfiguration).where(ProviderConfiguration.provider_key == provider_key))
    if not configuration:
        capability = provider.capabilities()[0]
        configuration = ProviderConfiguration(provider_key=provider_key, modality=capability.modality)
        db.add(configuration)
    configuration.enabled = payload.enabled
    configuration.local = provider.key in {"piper", "espeak-ng"}
    configuration.capabilities = [{
        "modality": capability.modality,
        "model": capability.model,
        "features": list(capability.features),
        "licensing": capability.licensing,
    } for capability in provider.capabilities()]
    configuration.terms_url = payload.terms_url
    configuration.secret_ref = payload.secret_ref
    db.commit()
    db.refresh(configuration)
    available, reason = provider.available()
    return {
        "configuration": _dump(configuration),
        "available": available,
        "unavailable_reason": reason,
        "paid_calls_enabled": False,
        "notice": "Configuration is saved without storing credentials. Enabling this record does not activate an unavailable adapter or permit paid calls.",
    }


@router.get("/assets/{asset_id}/file")
def download_asset(asset_id: UUID, db: Session = Depends(get_db)):
    asset = db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(404, "Asset not found")
    if asset.status != "ready":
        raise HTTPException(409, "Asset is not ready for review")
    try:
        path = resolve_input_path(asset.storage_path)
    except (OSError, ValueError) as exc:
        raise HTTPException(404, "Asset file is missing or unavailable") from exc
    return FileResponse(path, filename=path.name, media_type="video/mp4" if path.suffix.lower() == ".mp4" else None)


@router.get("/episodes/{episode_id}/visual-search")
def visual_search(episode_id: UUID, query: str = Query(min_length=2, max_length=200), limit: int = Query(default=10, ge=1, le=20), db: Session = Depends(get_db)):
    if not db.get(Episode, episode_id):
        raise HTTPException(404, "Episode not found")
    try:
        results = search_commons(query, limit)
    except (OSError, ValueError) as exc:
        raise HTTPException(502, f"Wikimedia Commons search failed: {type(exc).__name__}") from exc
    return {"provider": "wikimedia_commons", "results": results, "notice": "Only files with a recognized public-domain, CC0, or CC BY licence can be imported. Every imported file remains unverified until a human reviews its licence and any non-copyright restrictions."}


@router.post("/episodes/{episode_id}/visual-import", status_code=201)
def import_visual(episode_id: UUID, payload: CommonsImportInput, db: Session = Depends(get_db)):
    if not db.get(Episode, episode_id):
        raise HTTPException(404, "Episode not found")
    relative_path = f"assets/commons-{uuid4().hex}"
    try:
        result = import_commons_file(payload.file_title, relative_path)
    except (OSError, ValueError, URLError, subprocess.SubprocessError) as exc:
        raise HTTPException(422, f"Commons media import failed: {type(exc).__name__}") from exc
    asset = Asset(
        episode_id=episode_id,
        name=payload.file_title.removeprefix("File:")[:250],
        asset_type=result["media_type"],
        storage_path=result["storage_path"],
        source_url=result["file_page_url"],
        license_type=result["license_type"],
        license_url=result["license_url"],
        attribution=result["attribution"] or "Attribution metadata was not provided by Commons",
        license_notes="Imported from Wikimedia Commons. Human licence and restriction review is required before use.",
        license_status="unverified",
        status="pending",
        file_size_bytes=result["file_size_bytes"],
        mime_type=result["mime_type"],
    )
    try:
        db.add(asset)
        db.commit()
        db.refresh(asset)
    except Exception:
        db.rollback()
        resolve_output_path(result["storage_path"]).unlink(missing_ok=True)
        raise
    return {"asset": _dump(asset), "notice": "Downloaded media is pending human licence review and is not yet eligible for timeline use."}


@router.post("/scripts/{script_id}/narration", status_code=201)
def create_narration(script_id: UUID, section_id: UUID | None = None, db: Session = Depends(get_db)):
    script = db.get(Script, script_id)
    if not script:
        raise HTTPException(404, "Script not found")
    if script.status != "approved":
        raise HTTPException(409, "Approve the script before generating narration")
    if section_id:
        section = db.get(ScriptSection, section_id)
        if not section or section.script_id != script.id:
            raise HTTPException(404, "Script section not found")
        text_to_speak, suffix = section.narration, str(section.id)
    else:
        text_to_speak, suffix = script.content, str(script.id)
    relative_path = f"audio/narration-{suffix}-{uuid4().hex}.wav"
    try:
        registry = build_provider_registry()
        piper = registry.get("piper")
        espeak = registry.get("espeak-ng")
        piper_available, _ = piper.available()
        espeak_available, _ = espeak.available()
        provider = piper if piper_available and _provider_enabled(db, "piper") else espeak
        if not provider.available()[0] or not _provider_enabled(db, provider.key):
            raise ProviderUnavailableError("Neither enabled local Piper nor eSpeak NG is available")
        generated = provider.generate(GenerationInput(prompt=text_to_speak, modality="tts", output_path=relative_path))
        result = {"path": generated.output_path, "bytes": generated.usage.get("output_bytes"), "provider": generated.provider_key, "voice": generated.model}
    except ProviderUnavailableError as exc:
        raise HTTPException(503, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, f"Local narration synthesis failed: {type(exc).__name__}") from exc
    asset = Asset(episode_id=script.episode_id, name=f"Narration v{script.version}", asset_type="narration", storage_path=relative_path, status="ready", license_status="not_applicable")
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return {"asset": _dump(asset), "provider_result": result}


@router.get("/episodes/{episode_id}/budget")
def get_budget(episode_id: UUID, db: Session = Depends(get_db)):
    budget = db.scalar(select(ProductionBudget).where(ProductionBudget.episode_id == episode_id))
    if not budget:
        raise HTTPException(404, "Budget not found")
    return _dump(budget)


@router.patch("/episodes/{episode_id}/budget")
def update_budget(episode_id: UUID, payload: BudgetUpdate, db: Session = Depends(get_db)):
    budget = db.scalar(select(ProductionBudget).where(ProductionBudget.episode_id == episode_id))
    if not budget:
        raise HTTPException(404, "Budget not found")
    if payload.limit_amount < budget.spent_amount:
        raise HTTPException(409, "Budget limit cannot be lower than recorded spending")
    budget.mode = payload.mode
    budget.limit_amount = payload.limit_amount
    budget.max_regenerations = payload.max_regenerations
    db.commit()
    db.refresh(budget)
    return _dump(budget)


@router.post("/episodes/{episode_id}/generation-requests", status_code=201)
def request_generation(episode_id: UUID, payload: GenerationRequestInput, db: Session = Depends(get_db)):
    budget = db.scalar(select(ProductionBudget).where(ProductionBudget.episode_id == episode_id))
    if not budget:
        raise HTTPException(404, "Episode budget not found")
    if not db.get(Episode, episode_id):
        raise HTTPException(404, "Episode not found")
    if payload.scene_id:
        scene = db.get(ScenePlan, payload.scene_id)
        if not scene:
            raise HTTPException(404, "Scene not found")
        script = db.get(Script, scene.script_id)
        if not script or script.episode_id != episode_id:
            raise HTTPException(409, "Scene must belong to the requested episode")
    provider_registry = build_provider_registry()
    try:
        provider = provider_registry.get(payload.provider_key)
        provider_available, unavailable_reason = provider.available()
    except ProviderUnavailableError as exc:
        provider = None
        provider_available = False
        unavailable_reason = str(exc)
    local_supported = (
        provider is not None
        and provider.key in {"piper", "espeak-ng"}
        and payload.modality == "tts"
        and provider_available
        and _provider_enabled(db, provider.key)
    )
    estimate = 0.0
    if local_supported:
        try:
            estimate = provider.estimate(GenerationInput(prompt=payload.prompt, modality=payload.modality)).amount
        except (ProviderUnavailableError, ValueError):
            local_supported = False
            unavailable_reason = "Provider cannot provide a trustworthy cost estimate"
    authorized = False if local_supported and estimate == 0 else payload.authorized
    if not local_supported:
        state = "provider_unavailable"
    elif estimate > 0:
        # This release never calls paid providers, even with user authorization.
        authorized = False
        state = "paid_disabled"
    elif estimate > budget.limit_amount - budget.spent_amount:
        state = "blocked_budget"
    else:
        state = "awaiting_execution"
    request = GenerationRequest(episode_id=episode_id, scene_id=payload.scene_id, modality=payload.modality, provider_key=payload.provider_key, prompt=payload.prompt, estimated_cost=estimate, authorized=authorized, status=state, result={"availability_reason": unavailable_reason} if not local_supported else None)
    db.add(request)
    db.commit()
    db.refresh(request)
    return _dump(request)


@router.post("/generation-requests/{request_id}/execute")
def execute_generation(request_id: UUID, db: Session = Depends(get_db)):
    generation = db.get(GenerationRequest, request_id)
    if not generation:
        raise HTTPException(404, "Generation request not found")
    if generation.status != "awaiting_execution":
        raise HTTPException(409, f"Generation request is not executable ({generation.status})")
    # Paid providers are deliberately not executable in this local release.
    # Explicit authorization is necessary for a later paid integration but
    # cannot override the global no-paid-calls rule.
    if generation.estimated_cost > 0 or generation.provider_key not in {"piper", "espeak-ng"} or generation.modality != "tts":
        raise HTTPException(409, "Paid provider execution is disabled in local mode")
    if not _provider_enabled(db, generation.provider_key):
        raise HTTPException(409, "Provider is disabled in configuration")
    budget = db.scalar(select(ProductionBudget).where(ProductionBudget.episode_id == generation.episode_id))
    if not budget or budget.mode == "zero_cost" and generation.estimated_cost > 0:
        raise HTTPException(409, "Production budget does not permit this operation")
    try:
        provider = build_provider_registry().get(generation.provider_key)
        available, reason = provider.available()
        if not available:
            raise ProviderUnavailableError(reason or "Provider unavailable")
        if generation.modality not in {cap.modality for cap in provider.capabilities()}:
            raise ProviderUnavailableError("Provider does not support the requested modality")
        output_path = f"audio/generation-{generation.id}.wav"
        request = GenerationInput(prompt=generation.prompt, modality=generation.modality, output_path=output_path, regeneration_of=str(generation.regeneration_of_id) if generation.regeneration_of_id else None)
        if generation.regeneration_of_id:
            previous = db.get(GenerationRequest, generation.regeneration_of_id)
            if not previous or previous.status != "completed" or not previous.result:
                raise ProviderUnavailableError("Previous generation result is unavailable")
            previous_output = GenerationOutput(
                provider_key=previous.provider_key,
                model=previous.provider_model or "unknown",
                modality=previous.modality,
                output_path=previous.result["output_path"],
                actual_cost=previous.actual_cost,
                currency=previous.currency,
                licensing=previous.licensing,
                usage=previous.usage,
            )
            result = provider.regenerate(request, previous_output)
        else:
            result = provider.generate(request)
    except ProviderUnavailableError as exc:
        generation.status = "provider_unavailable"
        generation.result = {"error": str(exc)}
        db.commit()
        raise HTTPException(503, str(exc)) from exc
    except (OSError, RuntimeError, ValueError) as exc:
        generation.status = "failed"
        generation.result = {"error": type(exc).__name__}
        db.commit()
        raise HTTPException(502, f"Local generation failed: {type(exc).__name__}") from exc
    if result.actual_cost > generation.estimated_cost:
        generation.status = "cost_exceeded"
        generation.actual_cost = result.actual_cost
        generation.result = {"output_path": result.output_path, "cost_exceeded": True}
        db.commit()
        raise HTTPException(409, "Provider actual cost exceeded the authorized estimate")
    asset = Asset(episode_id=generation.episode_id, name=f"Generated {generation.modality} {generation.id}", asset_type="narration" if generation.modality == "tts" else generation.modality, storage_path=result.output_path, status="ready", license_status="not_applicable" if generation.modality == "tts" else "unverified")
    generation.status = "completed"
    generation.actual_cost = result.actual_cost
    generation.currency = result.currency
    generation.provider_model = result.model
    generation.usage = result.usage
    generation.licensing = result.licensing
    generation.result = {"output_path": result.output_path, "provider_request_id": result.provider_request_id}
    db.add(asset)
    db.commit()
    db.refresh(generation)
    return {"generation": _dump(generation), "asset": _dump(asset)}


@router.post("/generation-requests/{request_id}/regenerate", status_code=201)
def regenerate(request_id: UUID, payload: RegenerationInput, db: Session = Depends(get_db)):
    previous = db.get(GenerationRequest, request_id)
    if not previous:
        raise HTTPException(404, "Generation request not found")
    if previous.status != "completed":
        raise HTTPException(409, "Only completed generation requests can be regenerated")
    budget = db.scalar(select(ProductionBudget).where(ProductionBudget.episode_id == previous.episode_id))
    if not budget:
        raise HTTPException(404, "Production budget not found")
    count = db.scalar(select(func.count()).select_from(GenerationRequest).where(
        GenerationRequest.episode_id == previous.episode_id,
        GenerationRequest.scene_id == previous.scene_id,
        GenerationRequest.regeneration_of_id.is_not(None),
    )) or 0
    if count >= budget.max_regenerations:
        raise HTTPException(409, "Production regeneration limit reached")
    try:
        provider = build_provider_registry().get(previous.provider_key)
        available, reason = provider.available()
    except ProviderUnavailableError as exc:
        raise HTTPException(503, str(exc)) from exc
    request = GenerationRequest(
        episode_id=previous.episode_id,
        scene_id=previous.scene_id,
        regeneration_of_id=previous.id,
        modality=previous.modality,
        provider_key=previous.provider_key,
        prompt=payload.prompt or previous.prompt,
        estimated_cost=previous.estimated_cost,
        authorized=previous.authorized,
        status=("awaiting_execution" if available else "provider_unavailable")
        if previous.provider_key in {"piper", "espeak-ng"} and previous.modality == "tts" and previous.estimated_cost == 0
        else "paid_disabled",
        retry_count=previous.retry_count + 1,
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return _dump(request)


@router.post("/episodes/{episode_id}/publishing-packages", status_code=201)
def create_package(episode_id: UUID, payload: PublishingPackageInput, db: Session = Depends(get_db)):
    if not db.get(Episode, episode_id):
        raise HTTPException(404, "Episode not found")
    if payload.timeline_id:
        timeline = db.get(TimelineComposition, payload.timeline_id)
        if not timeline or timeline.episode_id != episode_id:
            raise HTTPException(409, "Package timeline must belong to the same episode")
    item = PublishingPackage(episode_id=episode_id, timeline_id=payload.timeline_id, title=payload.title, description=payload.description, tags=payload.tags)
    db.add(item)
    db.commit()
    db.refresh(item)
    return _dump(item)


@router.get("/episodes/{episode_id}/publishing-packages")
def list_publishing_packages(episode_id: UUID, db: Session = Depends(get_db)):
    if not db.get(Episode, episode_id):
        raise HTTPException(404, "Episode not found")
    items = db.scalars(select(PublishingPackage).where(PublishingPackage.episode_id == episode_id).order_by(PublishingPackage.created_at.desc())).all()
    return [_dump(item) for item in items]


@router.patch("/publishing-packages/{package_id}")
def update_publishing_package(package_id: UUID, payload: PublishingPackageUpdate, db: Session = Depends(get_db)):
    package = db.get(PublishingPackage, package_id)
    if not package:
        raise HTTPException(404, "Publishing package not found")
    if package.status != "draft":
        raise HTTPException(409, "Only draft publishing metadata can be edited")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(400, "No publishing metadata supplied")
    if any(value is None for value in updates.values()):
        raise HTTPException(422, "Publishing metadata fields cannot be null")
    for key, value in updates.items():
        setattr(package, key, value)
    db.commit()
    db.refresh(package)
    return _dump(package)


@router.post("/publishing-packages/{package_id}/approve")
def approve_package(package_id: UUID, payload: ApprovalInput, db: Session = Depends(get_db)):
    package = db.get(PublishingPackage, package_id)
    if not package:
        raise HTTPException(404, "Publishing package not found")
    if not payload.confirmed:
        package.status = "changes_requested"
    else:
        if not package.timeline_id:
            raise HTTPException(409, "Package must reference a reviewed timeline")
        timeline = db.get(TimelineComposition, package.timeline_id)
        if not timeline or timeline.episode_id != package.episode_id:
            raise HTTPException(409, "Package timeline must belong to the same episode")
        technical_passed = db.scalar(select(QualityEvaluation.id).where(
            QualityEvaluation.timeline_id == timeline.id,
            QualityEvaluation.kind == "technical",
            QualityEvaluation.passed.is_(True),
        ))
        if not technical_passed:
            raise HTTPException(409, "Technical QC must pass before publishing approval")
        editorial_passed = db.scalar(select(QualityEvaluation.id).where(
            QualityEvaluation.timeline_id == timeline.id,
            QualityEvaluation.kind == "editorial",
            QualityEvaluation.passed.is_(True),
        ))
        if not editorial_passed:
            raise HTTPException(409, "Editorial QC must pass before publishing approval")
        if not timeline or timeline.status != "visual_reviewed":
            raise HTTPException(409, "Human visual review must pass before approval")
        package.status, package.approved_by, package.approved_at = "approved", payload.approver, datetime.now(UTC)
    db.commit()
    return _dump(package)

