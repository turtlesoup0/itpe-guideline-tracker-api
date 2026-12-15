"""add_guideline_exam_relevance

시험 관련도 점수 — 기본 목록에서 잡음을 지우지 않고 내리기 위한 값.
값은 scripts/recompute_relevance.py 가 채운다 (마이그레이션은 컬럼만 만든다).

Revision ID: b9e4d7a1c3f6
Revises: f4b2c8d1e5a3
Create Date: 2026-12-15

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'b9e4d7a1c3f6'
down_revision: str | Sequence[str] | None = 'f4b2c8d1e5a3'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'guidelines',
        sa.Column(
            'exam_relevance', sa.Float(), nullable=True,
            comment='시험 관련도 점수 (relevance.score; 높을수록 시험에 가까움)',
        ),
    )
    op.create_index(
        op.f('ix_guidelines_exam_relevance'), 'guidelines', ['exam_relevance'],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_guidelines_exam_relevance'), table_name='guidelines')
    op.drop_column('guidelines', 'exam_relevance')
