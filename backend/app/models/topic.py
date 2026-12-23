import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

if TYPE_CHECKING:
    from app.models.research_claim import ResearchClaim
    from app.models.research_dossier import ResearchDossier


class Topic(Base):
    __tablename__ = "topics"

    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_topics_dedupe_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    normalized_title: Mapped[str] = mapped_column(String(300), nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_publisher: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_provider: Mapped[str | None] = mapped_column(String(100), nullable=True)
    retrieved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(30), default="discovered", nullable=False
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    score: Mapped["TopicScore | None"] = relationship(
        back_populates="topic", uselist=False, cascade="all, delete-orphan"
    )
    dossier: Mapped["ResearchDossier | None"] = relationship(
        back_populates="topic", uselist=False, cascade="all, delete-orphan"
    )
    claims: Mapped[list["ResearchClaim"]] = relationship(
        back_populates="topic", cascade="all, delete-orphan"
    )


class TopicScore(Base):
    __tablename__ = "topic_scores"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    topic_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("topics.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    curiosity: Mapped[float] = mapped_column(Float, nullable=False)
    international_relevance: Mapped[float] = mapped_column(Float, nullable=False)
    originality: Mapped[float] = mapped_column(Float, nullable=False)
    visual_storytelling: Mapped[float] = mapped_column(Float, nullable=False)
    researchability: Mapped[float] = mapped_column(Float, nullable=False)
    documentary_depth: Mapped[float] = mapped_column(Float, nullable=False)
    competition_saturation: Mapped[float] = mapped_column(Float, nullable=False)
    final_score: Mapped[float] = mapped_column(Float, nullable=False)
    rationale: Mapped[dict] = mapped_column(JSON, nullable=False)
    scored_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    topic: Mapped["Topic"] = relationship(back_populates="score")
