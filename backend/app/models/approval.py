import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

if TYPE_CHECKING:
    from app.models.asset import Asset
    from app.models.episode import Episode
    from app.models.script import Script


class Approval(Base):
    __tablename__ = "approvals"

    __table_args__ = (
        Index(
            "uq_approvals_pending_episode_stage",
            "episode_id",
            "stage",
            unique=True,
            postgresql_where=text(
                "decision = 'pending' "
                "AND script_id IS NULL "
                "AND asset_id IS NULL "
                "AND stage IN ('research', 'publishing')"
            ),
        ),
        Index(
            "uq_approvals_pending_script",
            "episode_id",
            "script_id",
            unique=True,
            postgresql_where=text("decision = 'pending' AND stage = 'script'"),
        ),
        Index(
            "uq_approvals_pending_asset",
            "episode_id",
            "asset_id",
            unique=True,
            postgresql_where=text("decision = 'pending' AND stage = 'final_video'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    episode_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("episodes.id", ondelete="CASCADE"),
        nullable=False,
    )

    script_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scripts.id", ondelete="SET NULL"),
        nullable=True,
    )

    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="SET NULL"),
        nullable=True,
    )

    stage: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    decision: Mapped[str] = mapped_column(
        String(30),
        default="pending",
        nullable=False,
    )

    reviewer: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    comments: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    episode: Mapped["Episode"] = relationship()
    script: Mapped["Script | None"] = relationship()
    asset: Mapped["Asset | None"] = relationship()
