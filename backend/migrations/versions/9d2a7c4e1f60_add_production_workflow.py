"""Add the topic-to-production workflow domain.

Revision ID: 9d2a7c4e1f60
Revises: e37d1e500eab
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

# Importing models registers the historical and new tables in Base.metadata.
import app.models  # noqa: F401
from app.db.session import Base

revision: str = "9d2a7c4e1f60"
down_revision: str | Sequence[str] | None = "e37d1e500eab"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "topics",
    "content_profiles",
    "editorial_formats",
    "editorial_plans",
    "research_dossiers",
    "evidence_items",
    "script_sections",
    "scene_plans",
    "timeline_compositions",
    "quality_evaluations",
    "provider_configurations",
    "production_budgets",
    "generation_requests",
    "publishing_packages",
)


def upgrade() -> None:
    bind = op.get_bind()
    for name in TABLES:
        Base.metadata.tables[name].create(bind=bind, checkfirst=False)
    op.add_column("episodes", sa.Column("editorial_plan_id", sa.UUID(), nullable=True))
    op.create_foreign_key("fk_episodes_editorial_plan_id", "episodes", "editorial_plans", ["editorial_plan_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_episodes_editorial_plan_id", "episodes", ["editorial_plan_id"], unique=False)
    op.drop_constraint("ck_media_jobs_job_type", "media_jobs", type_="check")
    op.create_check_constraint(
        "ck_media_jobs_job_type",
        "media_jobs",
        "job_type IN ('metadata_extraction', 'checksum', 'audio_processing', 'video_processing', 'thumbnail_generation', 'video_render', 'timeline_render')",
    )


def downgrade() -> None:
    bind = op.get_bind()
    op.drop_constraint("ck_media_jobs_job_type", "media_jobs", type_="check")
    op.create_check_constraint(
        "ck_media_jobs_job_type",
        "media_jobs",
        "job_type IN ('metadata_extraction', 'checksum', 'audio_processing', 'video_processing', 'thumbnail_generation', 'video_render')",
    )
    op.drop_index("ix_episodes_editorial_plan_id", table_name="episodes")
    op.drop_constraint("fk_episodes_editorial_plan_id", "episodes", type_="foreignkey")
    op.drop_column("episodes", "editorial_plan_id")
    for name in reversed(TABLES):
        Base.metadata.tables[name].drop(bind=bind, checkfirst=True)
