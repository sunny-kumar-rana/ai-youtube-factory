"""Add asset reference to approvals

Revision ID: 94e7f29e7d25
Revises: 1f596ad8283a
Create Date: 2026-12-21 12:56:47.589439

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '94e7f29e7d25'
down_revision: Union[str, Sequence[str], None] = '1f596ad8283a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None



def upgrade() -> None:
    op.add_column(
        "approvals",
        sa.Column("asset_id", sa.UUID(), nullable=True),
    )

    op.create_foreign_key(
        "fk_approvals_asset_id_assets",
        "approvals",
        "assets",
        ["asset_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_approvals_asset_id_assets",
        "approvals",
        type_="foreignkey",
    )

    op.drop_column("approvals", "asset_id")
