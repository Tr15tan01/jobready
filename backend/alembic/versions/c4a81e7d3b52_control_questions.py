"""control questions and their claim checks

Revision ID: c4a81e7d3b52
Revises: 7b1f0c2d9e41
Create Date: 2026-12-27 18:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'c4a81e7d3b52'
down_revision: Union[str, None] = '7b1f0c2d9e41'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('interview_questions', sa.Column('is_control', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column('answer_evaluations', sa.Column('claim_check', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('answer_evaluations', 'claim_check')
    op.drop_column('interview_questions', 'is_control')
