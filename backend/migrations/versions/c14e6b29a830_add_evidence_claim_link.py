"""Add an explicit claim key to research evidence.

Revision ID: c14e6b29a830
Revises: 9d2a7c4e1f60
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "c14e6b29a830"
down_revision: str | Sequence[str] | None = "9d2a7c4e1f60"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("evidence_items")}
    if "claim_text" not in columns:
        op.add_column("evidence_items", sa.Column("claim_text", sa.Text(), nullable=True))


def downgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("evidence_items")}
    if "claim_text" in columns:
        op.drop_column("evidence_items", "claim_text")
