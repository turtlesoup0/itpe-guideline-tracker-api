"""merge fsc_date_selector and exam_relevance

금융위 날짜 선택자(f3a9c1d07e52)와 시험 관련도(b9e4d7a1c3f6)가 각각 d1e8b3c62a47
이후로 갈라져 있어 하나로 잇는다. 스키마 변경 없음.

Revision ID: a4d8e2f6b013
Revises: b9e4d7a1c3f6, f3a9c1d07e52
Create Date: 2026-12-26

"""
from typing import Sequence, Union

# revision identifiers, used by Alembic.
revision: str = 'a4d8e2f6b013'
down_revision: Union[str, Sequence[str], None] = ('b9e4d7a1c3f6', 'f3a9c1d07e52')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
