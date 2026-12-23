"""Additive production workflow records for the topic-to-publish pipeline."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class Topic(Base):
    __tablename__ = "topics"
    __table_args__ = (UniqueConstraint("dedupe_key", name="uq_topics_dedupe_key"),)

    id = _id()
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    normalized_title: Mapped[str] = mapped_column(String(300), nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(100), default="general", nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    source_publisher: Mapped[str | None] = mapped_column(String(200))
    intake_kind: Mapped[str] = mapped_column(String(20), default="manual", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="discovered", nullable=False)
    score: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class ContentProfile(Base):
    __tablename__ = "content_profiles"
    __table_args__ = (UniqueConstraint("name", "version", name="uq_content_profile_name_version"),)

    id = _id()
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    subject_tags: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    audience: Mapped[str] = mapped_column(Text, default="General audience", nullable=False)
    voice_style: Mapped[str] = mapped_column(String(100), default="clear documentary", nullable=False)
    language: Mapped[str] = mapped_column(String(20), default="en", nullable=False)
    policy: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class EditorialFormat(Base):
    __tablename__ = "editorial_formats"
    __table_args__ = (UniqueConstraint("slug", "version", name="uq_editorial_format_slug_version"),)

    id = _id()
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    config: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class EditorialPlan(Base):
    __tablename__ = "editorial_plans"

    id = _id()
    topic_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("topics.id", ondelete="CASCADE"), nullable=False, index=True)
    profile_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("content_profiles.id"), nullable=False)
    format_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("editorial_formats.id"), nullable=False)
    framing: Mapped[str] = mapped_column(Text, nullable=False)
    promise: Mapped[str] = mapped_column(Text, nullable=False)
    target_duration_seconds: Mapped[int] = mapped_column(Integer, default=600, nullable=False)
    tone: Mapped[str] = mapped_column(String(100), default="investigative", nullable=False)
    spoiler_policy: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(30), default="draft", nullable=False)
    plan_snapshot: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class ResearchDossier(Base):
    __tablename__ = "research_dossiers"
    __table_args__ = (UniqueConstraint("topic_id", "version", name="uq_research_dossier_topic_version"),)

    id = _id()
    topic_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("topics.id", ondelete="CASCADE"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    open_questions: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    state: Mapped[str] = mapped_column(String(30), default="draft", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class EvidenceItem(Base):
    __tablename__ = "evidence_items"
    __table_args__ = (Index("ix_evidence_topic_kind", "topic_id", "kind"),)

    id = _id()
    topic_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("topics.id", ondelete="CASCADE"), nullable=False)
    dossier_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("research_dossiers.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(30), default="fact", nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    claim_text: Mapped[str | None] = mapped_column(Text)
    source_title: Mapped[str] = mapped_column(String(300), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    publisher: Mapped[str | None] = mapped_column(String(200))
    published_at: Mapped[str | None] = mapped_column(String(40))
    reliability: Mapped[str] = mapped_column(String(30), default="unassessed", nullable=False)
    relation: Mapped[str] = mapped_column(String(30), default="supports", nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ScriptSection(Base):
    __tablename__ = "script_sections"
    __table_args__ = (UniqueConstraint("script_id", "position", name="uq_script_section_position"),)

    id = _id()
    script_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("scripts.id", ondelete="CASCADE"), nullable=False, index=True)
    heading: Mapped[str] = mapped_column(String(250), nullable=False)
    narration: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    target_seconds: Mapped[float] = mapped_column(Float, default=60, nullable=False)
    evidence_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)


class ScenePlan(Base):
    __tablename__ = "scene_plans"
    __table_args__ = (UniqueConstraint("script_id", "position", name="uq_scene_script_position"),)

    id = _id()
    script_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("scripts.id", ondelete="CASCADE"), nullable=False, index=True)
    section_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("script_sections.id", ondelete="SET NULL"))
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    start_seconds: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, default=8, nullable=False)
    visual_intent: Mapped[str] = mapped_column(Text, nullable=False)
    method: Mapped[str] = mapped_column(String(30), default="motion_graphic", nullable=False)
    motion: Mapped[str] = mapped_column(String(30), default="static", nullable=False)
    continuity_key: Mapped[str | None] = mapped_column(String(100))
    selected_asset_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("assets.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(30), default="planned", nullable=False)
    notes: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)


class TimelineComposition(Base):
    __tablename__ = "timeline_compositions"
    __table_args__ = (UniqueConstraint("episode_id", "revision", name="uq_timeline_episode_revision"),)

    id = _id()
    episode_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("episodes.id", ondelete="CASCADE"), nullable=False, index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    manifest: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False)
    render_asset_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("assets.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class QualityEvaluation(Base):
    __tablename__ = "quality_evaluations"

    id = _id()
    episode_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("episodes.id", ondelete="CASCADE"), nullable=False, index=True)
    timeline_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("timeline_compositions.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    findings: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    reviewer: Mapped[str | None] = mapped_column(String(150))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ProviderConfiguration(Base):
    __tablename__ = "provider_configurations"

    id = _id()
    provider_key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    modality: Mapped[str] = mapped_column(String(30), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    local: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    capabilities: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    terms_url: Mapped[str | None] = mapped_column(Text)
    secret_ref: Mapped[str | None] = mapped_column(String(250))


class ProductionBudget(Base):
    __tablename__ = "production_budgets"

    id = _id()
    episode_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("episodes.id", ondelete="CASCADE"), unique=True)
    mode: Mapped[str] = mapped_column(String(20), default="zero_cost", nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    limit_amount: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    spent_amount: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    max_regenerations: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class GenerationRequest(Base):
    __tablename__ = "generation_requests"
    __table_args__ = (CheckConstraint("estimated_cost >= 0", name="ck_generation_estimated_cost_nonnegative"),)

    id = _id()
    episode_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("episodes.id", ondelete="CASCADE"), nullable=False, index=True)
    scene_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("scene_plans.id", ondelete="SET NULL"))
    regeneration_of_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("generation_requests.id", ondelete="SET NULL"))
    modality: Mapped[str] = mapped_column(String(30), nullable=False)
    provider_key: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_cost: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    authorized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="awaiting_authorization", nullable=False)
    result: Mapped[dict | None] = mapped_column(JSONB)
    actual_cost: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    provider_model: Mapped[str | None] = mapped_column(String(150))
    usage: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    licensing: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PublishingPackage(Base):
    __tablename__ = "publishing_packages"

    id = _id()
    episode_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("episodes.id", ondelete="CASCADE"), nullable=False, index=True)
    timeline_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("timeline_compositions.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tags: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String(150))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    external_video_id: Mapped[str | None] = mapped_column(String(150))

