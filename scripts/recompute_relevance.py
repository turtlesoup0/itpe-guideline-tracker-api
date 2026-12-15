"""시험 관련도(exam_relevance)를 모든 행에 다시 계산해 저장한다 (멱등).

가중치(app/services/relevance.py WEIGHTS)를 바꿨거나 exam_refs 를 갱신한 뒤 돌린다.
제외된 행도 계산한다 (복구했을 때 바로 올바른 값이 보이도록).

사용법:
    python scripts/recompute_relevance.py --dry-run   # 분포·임계값 곡선만
    python scripts/recompute_relevance.py
"""

import argparse
import asyncio
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.relevance import (  # noqa: E402
    DEFAULT_MIN_RELEVANCE,
    passes_default_view,
    score,
    threshold_curve,
)

CURVE = [3.0, 4.0, 5.0, 6.0, 6.5, 7.0]


async def main(dry_run: bool) -> None:
    from sqlalchemy import select

    from app.db.session import async_session_factory
    from app.models.agency import Agency
    from app.models.guideline import Guideline

    async with async_session_factory() as db:
        codes = dict((await db.execute(select(Agency.id, Agency.code))).all())
        rows = (await db.execute(select(Guideline))).scalars().all()

        changed = 0
        active: list[tuple[int, float, str]] = []
        for g in rows:
            s = score(g.title, g.item_type, codes.get(g.agency_id), g.exam_refs)
            if g.exam_relevance != s:
                changed += 1
                g.exam_relevance = s
            if g.excluded_at is None:
                active.append((g.id, s, g.item_type.value))

        exam_ids = {g.id for g in rows if g.excluded_at is None and (g.exam_refs or "").strip()}
        print(f"전체 {len(rows)}건, 활성 {len(active)}건, 값 변경 {changed}건")
        print("분포(활성):", sorted(Counter(s for _, s, _ in active).items()))
        for t in ("guideline", "announcement"):
            n = sum(1 for _, s, it in active if it == t)
            shown = sum(1 for _, s, it in active if it == t and passes_default_view(s, it))
            print(f"기본 목록 {t}: {shown}/{n} (하한 {DEFAULT_MIN_RELEVANCE[t]})")
        shown = [i for i, s, it in active if passes_default_view(s, it)]
        print(f"기본 목록 합계: {len(shown)}건")
        print("임계값 곡선(유형 무관 단일 하한):")
        for row in threshold_curve([(i, s) for i, s, _ in active], exam_ids, CURVE):
            print(f"  {row}")
        hidden_exam = [i for i in exam_ids if i not in set(shown)]
        print(f"exam_refs 보유 {len(exam_ids)}건 중 기본 목록 밖: {hidden_exam or '없음'}")

        if dry_run:
            await db.rollback()
            print("(dry-run — 변경 없음)")
        else:
            await db.commit()
            print("커밋 완료")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--dry-run", action="store_true")
    asyncio.run(main(parser.parse_args().dry_run))
