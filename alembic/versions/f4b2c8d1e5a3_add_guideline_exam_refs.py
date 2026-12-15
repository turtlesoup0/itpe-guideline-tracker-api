"""add_guideline_exam_refs

기출·모의 출제 이력 필드 — 시험에 나온 가이드라인을 표시하고,
수집 제외·병합 정리에서 보호한다.

Revision ID: f4b2c8d1e5a3
Revises: d1e8b3c62a47
Create Date: 2026-12-15

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'f4b2c8d1e5a3'
down_revision: str | Sequence[str] | None = 'd1e8b3c62a47'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'guidelines',
        sa.Column(
            'exam_refs', sa.Text(), nullable=True,
            comment='기출·모의 출제 이력 (값이 있으면 제외·병합 보호)',
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('guidelines', 'exam_refs')
