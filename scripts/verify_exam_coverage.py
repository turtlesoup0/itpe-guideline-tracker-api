"""기출 보강 적용 결과 확인 (읽기 전용).

출력: 전체 행 수, 규칙별 제외 수, 기본 목록 건수(유형별), exam_refs 보유 수,
기출 시드 문서의 존재 여부. DB 를 바꾸지 않는다.

    python scripts/verify_exam_coverage.py
"""

import asyncio
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


async def main() -> int:
    from sqlalchemy import select

    from app.db.session import async_session_factory
    from app.models.agency import Agency
    from app.models.guideline import Guideline
    from app.services.noise_rules import rule_id_from_note
    from app.services.relevance import passes_default_view, score
    from scripts.seed_exam_guidelines import EXAM_GUIDELINES, ExistingRow, plan_seed

    async with async_session_factory() as db:
        codes = dict((await db.execute(select(Agency.id, Agency.code))).all())
        rows = (await db.execute(select(Guideline))).scalars().all()

    active = [g for g in rows if g.excluded_at is None]
    by_rule = Counter(
        rule_id_from_note(g.exclusion_note) for g in rows
        if g.excluded_at is not None and rule_id_from_note(g.exclusion_note)
    )

    def rel(g) -> float:
        if g.exam_relevance is not None:
            return g.exam_relevance
        return score(g.title, g.item_type, codes.get(g.agency_id), g.exam_refs)

    view = Counter(
        g.item_type.value for g in active if passes_default_view(rel(g), g.item_type)
    )
    missing_rel = sum(1 for g in rows if g.exam_relevance is None)
    with_refs = [g for g in rows if (g.exam_refs or "").strip()]

    print(f"전체 {len(rows)}건 / 활성 {len(active)}건 / 제외 {len(rows) - len(active)}건")
    print(f"규칙 제외: {sum(by_rule.values())}건 {dict(by_rule)}")
    print(f"기본 목록: 합계 {sum(view.values())}건 {dict(view)}")
    print(f"exam_relevance 미계산 행: {missing_rel}건")
    refs_excluded = sum(g.excluded_at is not None for g in with_refs)
    print(f"exam_refs 보유: {len(with_refs)}건 (제외 상태 {refs_excluded}건)")

    existing = [
        ExistingRow(
            id=g.id, agency_code=codes.get(g.agency_id, "?"), title=g.title,
            source_url=g.source_url, exam_refs=g.exam_refs,
            excluded=g.excluded_at is not None,
        )
        for g in rows
    ]
    absent = 0
    print("기출 시드 문서:")
    for a in plan_seed(EXAM_GUIDELINES, existing):
        ok = a.kind == "noop"
        absent += not ok
        mark = "OK  " if ok else "MISS"
        print(f"  {mark} #{a.existing_id or '-'} {a.item['title'][:55]}")

    problems = []
    if absent:
        problems.append(f"시드 문서 {absent}건 없음/이력 미반영")
    if missing_rel:
        problems.append(f"exam_relevance 미계산 {missing_rel}건")
    if any(g.excluded_at is not None and rule_id_from_note(g.exclusion_note) for g in with_refs):
        problems.append("출제 이력 항목이 규칙으로 제외됨")
    print("결과:", "이상 없음" if not problems else " / ".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
