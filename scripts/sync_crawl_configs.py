"""
레지스트리(app/crawlers/registry.py)에 새로 추가한 크롤 소스를 DB crawl_configs 에 반영합니다.

POST /agencies/seed 는 이미 있는 기관을 통째로 건너뛰므로, 기존 기관에 소스를
추가했을 때는 이 스크립트로 빠진 config 만 넣는다.

멱등: (기관 코드, URL) 이 이미 있으면 건너뛴다. 기존 config 는 수정하지 않는다
(셀렉터·활성 여부를 DB 에서 손본 경우를 덮어쓰지 않기 위해).

사용법:
    cd itpe-guideline-tracker-api
    source .venv/bin/activate
    python scripts/sync_crawl_configs.py --dry-run
    python scripts/sync_crawl_configs.py
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.crawlers.registry import AGENCY_SEEDS, AgencySeed, CrawlTarget  # noqa: E402


def plan_missing_configs(
    seeds: list[AgencySeed], existing: set[tuple[str, str]], known_agencies: set[str]
) -> list[tuple[str, CrawlTarget]]:
    """DB 에 없는 (기관코드, target) 목록. 기관 자체가 없으면 제외(/agencies/seed 대상)."""
    missing: list[tuple[str, CrawlTarget]] = []
    for seed in seeds:
        if seed.code not in known_agencies:
            continue
        for t in seed.targets:
            if (seed.code, t.url) not in existing:
                missing.append((seed.code, t))
    return missing


async def main(dry_run: bool) -> None:
    from sqlalchemy import select

    from app.db.session import async_session_factory
    from app.models.agency import Agency, CrawlConfig, CrawlSchedule, CrawlSourceType

    async with async_session_factory() as db:
        agencies = {a.code: a.id for a in (await db.execute(select(Agency))).scalars()}
        code_of = {v: k for k, v in agencies.items()}
        existing = {
            (code_of.get(c.agency_id, "?"), c.url)
            for c in (await db.execute(select(CrawlConfig))).scalars()
        }
        missing = plan_missing_configs(AGENCY_SEEDS, existing, set(agencies))
        for code, t in missing:
            print(f"  ADD [{code}] {t.label} — {t.url}")
        if not missing:
            print("  추가할 config 없음")
        if dry_run or not missing:
            return
        for code, t in missing:
            db.add(CrawlConfig(
                agency_id=agencies[code],
                label=t.label,
                source_type=CrawlSourceType(t.source_type),
                schedule=CrawlSchedule(t.schedule),
                url=t.url,
                list_selector=t.list_selector,
                title_selector=t.title_selector,
                date_selector=t.date_selector,
                link_selector=t.link_selector,
                pagination_param=t.pagination_param,
                max_pages=t.max_pages,
                keyword_filter=",".join(t.keyword_filter) if t.keyword_filter else None,
                item_type=t.item_type,
                is_active=t.is_active,
            ))
        await db.commit()
        print(f"\nDone: {len(missing)} added")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    asyncio.run(main(parser.parse_args().dry_run))
