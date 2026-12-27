"""delivery measurements on answers

Revision ID: e5d2a90b6c14
Revises: c4a81e7d3b52
Create Date: 2026-12-28 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'e5d2a90b6c14'
down_revision: Union[str, None] = 'c4a81e7d3b52'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('interview_answers', sa.Column('delivery', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('interview_answers', 'delivery')
