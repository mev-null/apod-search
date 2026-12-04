"""create embedding_metadata table

Revision ID: 1b7f7d884c3f
Revises: a35ab80e7edf
Create Date: 2026-12-04 23:20:36.559049+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1b7f7d884c3f"
down_revision: str | Sequence[str] | None = "a35ab80e7edf"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "embedding_metadata",
        sa.Column("singleton", sa.Boolean(), nullable=False),
        sa.Column("model_name", sa.String(), nullable=False),
        sa.Column("dimension", sa.Integer(), nullable=False),
        sa.Column("text_version", sa.Integer(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("singleton", name="embedding_metadata_single_row"),
        sa.PrimaryKeyConstraint("singleton"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("embedding_metadata")
