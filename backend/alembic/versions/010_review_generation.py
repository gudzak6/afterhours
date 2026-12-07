"""Store which coaching skills wrote a Coach's Review.

Revision ID: 010_review_generation
Revises: 009_coach_reviews
Create Date: 2026-12-07
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "010_review_generation"
down_revision: str | None = "009_coach_reviews"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("coach_reviews", sa.Column("generation", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("coach_reviews") as batch:
        batch.drop_column("generation")
