"""language notes, custom interview topic, per-user AI cache

Revision ID: 7b1f0c2d9e41
Revises: 29c8a7a3f893
Create Date: 2026-12-27 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '7b1f0c2d9e41'
down_revision: Union[str, None] = '29c8a7a3f893'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PERSONAL = "('resume_extraction', 'job_matching', 'resume_generation', 'resume_suggestion', 'embedding')"


def upgrade() -> None:
    op.add_column('answer_evaluations', sa.Column('language_notes', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('interview_sessions', sa.Column('custom_topic', sa.String(length=300), nullable=True))
    op.add_column('ai_cache', sa.Column('user_id', sa.UUID(), nullable=True))
    op.create_index(op.f('ix_ai_cache_user_id'), 'ai_cache', ['user_id'], unique=False)
    op.create_foreign_key('fk_ai_cache_user_id_users', 'ai_cache', 'users', ['user_id'], ['id'], ondelete='CASCADE')
    # Old cache rows built from resumes have no owner recorded, so they could
    # never be deleted with an account. This is only a cache: the app rebuilds
    # an entry the next time it is needed. Resumes themselves are untouched.
    op.execute(f"DELETE FROM ai_cache WHERE feature IN {PERSONAL}")


def downgrade() -> None:
    op.drop_constraint('fk_ai_cache_user_id_users', 'ai_cache', type_='foreignkey')
    op.drop_index(op.f('ix_ai_cache_user_id'), table_name='ai_cache')
    op.drop_column('ai_cache', 'user_id')
    op.drop_column('interview_sessions', 'custom_topic')
    op.drop_column('answer_evaluations', 'language_notes')
