"""Add topic discovery, scoring, dossiers, and claim verification.

Revision ID: 5c0f8d2c1a7e
Revises: e37d1e500eab
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5c0f8d2c1a7e"
down_revision: str | Sequence[str] | None = "e37d1e500eab"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "topics",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("normalized_title", sa.String(length=300), nullable=False),
        sa.Column("dedupe_key", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("source_publisher", sa.String(length=200), nullable=True),
        sa.Column("source_provider", sa.String(length=100), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dedupe_key", name="uq_topics_dedupe_key"),
    )
    op.create_table(
        "topic_scores",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("topic_id", sa.UUID(), nullable=False),
        sa.Column("curiosity", sa.Float(), nullable=False),
        sa.Column("international_relevance", sa.Float(), nullable=False),
        sa.Column("originality", sa.Float(), nullable=False),
        sa.Column("visual_storytelling", sa.Float(), nullable=False),
        sa.Column("researchability", sa.Float(), nullable=False),
        sa.Column("documentary_depth", sa.Float(), nullable=False),
        sa.Column("competition_saturation", sa.Float(), nullable=False),
        sa.Column("final_score", sa.Float(), nullable=False),
        sa.Column("rationale", sa.JSON(), nullable=False),
        sa.Column("scored_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["topic_id"], ["topics.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("topic_id"),
    )
    op.create_table(
        "research_dossiers",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("topic_id", sa.UUID(), nullable=False),
        sa.Column("topic_overview", sa.Text(), nullable=True),
        sa.Column("central_question", sa.Text(), nullable=True),
        sa.Column("historical_scientific_context", sa.Text(), nullable=True),
        sa.Column("important_facts", sa.JSON(), nullable=False),
        sa.Column("supporting_evidence", sa.JSON(), nullable=False),
        sa.Column("conflicting_evidence", sa.JSON(), nullable=False),
        sa.Column("unverified_claims", sa.JSON(), nullable=False),
        sa.Column("research_gaps", sa.JSON(), nullable=False),
        sa.Column("narrative_angles", sa.JSON(), nullable=False),
        sa.Column("visual_opportunities", sa.JSON(), nullable=False),
        sa.Column("bibliography", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["topic_id"], ["topics.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("topic_id"),
    )
    op.create_table(
        "research_claims",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("topic_id", sa.UUID(), nullable=False),
        sa.Column("claim_text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("verification_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["topic_id"], ["topics.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "claim_source_links",
        sa.Column("claim_id", sa.UUID(), nullable=False),
        sa.Column("source_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["research_claims.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["research_sources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("claim_id", "source_id"),
    )

    op.alter_column("research_sources", "episode_id", nullable=True)
    op.add_column("research_sources", sa.Column("topic_id", sa.UUID(), nullable=True))
    op.add_column("research_sources", sa.Column("author", sa.String(length=200), nullable=True))
    op.add_column("research_sources", sa.Column("publication_date", sa.DateTime(timezone=True), nullable=True))
    op.add_column("research_sources", sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "research_sources",
        sa.Column("source_type", sa.String(length=40), nullable=False, server_default="secondary"),
    )
    op.add_column("research_sources", sa.Column("extracted_content", sa.Text(), nullable=True))
    op.add_column("research_sources", sa.Column("summary", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_research_sources_topic_id_topics",
        "research_sources",
        "topics",
        ["topic_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.alter_column("research_sources", "source_type", server_default=None)


def downgrade() -> None:
    op.drop_constraint("fk_research_sources_topic_id_topics", "research_sources", type_="foreignkey")
    for column in ("summary", "extracted_content", "source_type", "retrieved_at", "publication_date", "author", "topic_id"):
        op.drop_column("research_sources", column)
    op.alter_column("research_sources", "episode_id", nullable=False)
    op.drop_table("claim_source_links")
    op.drop_table("research_claims")
    op.drop_table("research_dossiers")
    op.drop_table("topic_scores")
    op.drop_table("topics")
