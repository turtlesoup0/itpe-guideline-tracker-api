"""활성 잡음 규칙(app/services/noise_rules.py)을 기존 행에 일괄 적용 / 되돌리기.

크롤 시점에는 guideline_sync 가 같은 규칙으로 새 항목을 걸러낸다. 이 스크립트는
규칙을 만들기 전에 이미 들어온 행을 정리한다.

- 행은 지우지 않는다: excluded_at·exclusion_category 를 세우고
  exclusion_note 에 'noise_rule:<id>' 를 남긴다 (판정 stage='noise_rule').
- 출제 이력(exam_refs)이 있는 행은 규칙에 걸리지 않는다.
- 이미 제외된 행은 건드리지 않는다 (사람이 고른 사유를 덮어쓰지 않음).
- 멱등: 다시 돌려도 새로 걸리는 행만 처리한다.

사용법:
    python scripts/apply_noise_rules.py --dry-run      # 규칙별 적중 목록만
    python scripts/apply_noise_rules.py                # 적용
    python scripts/apply_noise_rules.py --rollback     # 이 규칙으로 제외한 행 복구
"""

import argparse
import asyncio
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.noise_rules import NOISE_RULES, match_noise_rule  # noqa: E402


def plan_noise_exclusions(
    rows: list[tuple[int, str, str | None, str | None, str | None]],
) -> dict[str, list[int]]:
    """(id, title, agency_code, item_type, exam_refs) → {rule_id: [id, ...]} (순수 함수)."""
    plan: dict[str, list[int]] = defaultdict(list)
    for gid, title, code, itype, refs in rows:
        rule = match_noise_rule(title, code, itype, refs)
        if rule:
            plan[rule.id].append(gid)
    return dict(plan)


async def main(dry_run: bool, rollback: bool) -> None:
    from sqlalchemy import select

    from app.db.session import async_session_factory
    from app.models.agency import Agency
    from app.models.guideline import Guideline
    from app.services.exclusion import (
        NOISE_RULE_STAGE,
        exclude_guideline,
        restore_guideline,
    )
    from app.services.noise_rules import NOTE_PREFIX, note_for, rule_id_from_note

    async with async_session_factory() as db:
        codes = dict((await db.execute(select(Agency.id, Agency.code))).all())

        if rollback:
            rows = (
                await db.execute(
                    select(Guideline).where(
                        Guideline.exclusion_note.like(f"{NOTE_PREFIX}%")
                    )
                )
            ).scalars().all()
            by_rule: dict[str, int] = defaultdict(int)
            for g in rows:
                by_rule[rule_id_from_note(g.exclusion_note) or "?"] += 1
                print(f"  복구 #{g.id} {g.title[:60]}")
                if not dry_run:
                    await restore_guideline(db, g)
            print(f"규칙 제외 복구 대상: {len(rows)}건 {dict(by_rule)}")
        else:
            active = (
                await db.execute(select(Guideline).where(Guideline.excluded_at.is_(None)))
            ).scalars().all()
            by_id = {g.id: g for g in active}
            plan = plan_noise_exclusions([
                (g.id, g.title, codes.get(g.agency_id), g.item_type.value, g.exam_refs)
                for g in active
            ])
            rules = {r.id: r for r in NOISE_RULES}
            total = 0
            for rule in NOISE_RULES:
                ids = plan.get(rule.id, [])
                total += len(ids)
                print(f"[{rule.id}] {len(ids)}건 — {rule.description}")
                for gid in ids:
                    print(f"    #{gid} {by_id[gid].title[:60]}")
            print(f"활성 {len(active)}건 중 규칙 제외 {total}건")
            if not dry_run:
                for rid, ids in plan.items():
                    rule = rules[rid]
                    for gid in ids:
                        await exclude_guideline(
                            db, by_id[gid], rule.category,
                            note=note_for(rule), stage=NOISE_RULE_STAGE,
                        )

        if dry_run:
            await db.rollback()
            print("(dry-run — 변경 없음)")
        else:
            await db.commit()
            print("커밋 완료")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--rollback", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.dry_run, args.rollback))
