"""drop the hnsw index on embedding

Revision ID: a35ab80e7edf
Revises: b48ca1240575
Create Date: 2026-12-04 23:07:35.530115+00:00

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a35ab80e7edf"
down_revision: str | Sequence[str] | None = "b48ca1240575"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_index(
        "ix_astronomy_pictures_embedding_hnsw",
        table_name="astronomy_pictures",
        postgresql_using="hnsw",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.create_index(
        "ix_astronomy_pictures_embedding_hnsw",
        "astronomy_pictures",
        ["embedding"],
        unique=False,
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
