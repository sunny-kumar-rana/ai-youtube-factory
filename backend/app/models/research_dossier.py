import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

if TYPE_CHECKING:
    from app.models.topic import Topic


class ResearchDossier(Base):
    __tablename__ = "research_dossiers"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    topic_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("topics.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    topic_overview: Mapped[str | None] = mapped_column(Text, nullable=True)
    central_question: Mapped[str | None] = mapped_column(Text, nullable=True)
    historical_scientific_context: Mapped[str | None] = mapped_column(Text, nullable=True)
    important_facts: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    supporting_evidence: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    conflicting_evidence: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    unverified_claims: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    research_gaps: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    narrative_angles: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    visual_opportunities: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    bibliography: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    topic: Mapped["Topic"] = relationship(back_populates="dossier")
