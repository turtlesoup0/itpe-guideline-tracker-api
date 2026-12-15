"""GET /guidelines 관련도 필터와 규칙 제외·복구를 SQLite 메모리 DB 로 확인한다.

운영 Postgres 에 붙지 않는다 (get_db 의존성을 바꿔 끼움).
"""

import asyncio

import httpx
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  (모든 테이블 등록)
from app.db.session import get_db
from app.main import app
from app.models.agency import Agency
from app.models.base import Base
from app.models.crawl_decision import CrawlDecision
from app.models.guideline import Guideline, GuidelineCategory, ItemType
from app.services.exclusion import NOISE_RULE_STAGE, exclude_guideline, restore_guideline
from app.services.noise_rules import match_noise_rule, note_for

ROWS = [
    # id, agency, type, title, exam_refs, stored relevance(None 이면 조회 시 계산)
    (1, "KISA", "guideline", "제로트러스트 가이드라인 2.0", None, None),
    (2, "PIPC", "guideline", "[과거 안내서] 가명정보 처리 가이드라인(2024.2.)", None, None),
    (3, "KCC", "announcement", "2026년 제27차 위원회 결과", None, None),
    (4, "KCC", "announcement", "2026년 제28차 위원회 결과", "137회 관리", None),
    (5, "NIS", "announcement", "국정원, 『AI보안 가이드북』 배포", None, None),
    (6, "MOIS", "guideline", "행정기관 및 공공기관 정보시스템 구축·운영 지침", None, 0.5),
]


def _run(coro):
    return asyncio.run(coro)


async def _setup():
    engine = create_async_engine(
        "sqlite+aiosqlite://", poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db:
        codes = {"KISA": 1, "PIPC": 2, "KCC": 3, "NIS": 4, "MOIS": 5}
        for code, aid in codes.items():
            db.add(Agency(id=aid, code=code, name=code, short_name=code, homepage_url="x"))
        for gid, code, itype, title, refs, rel in ROWS:
            db.add(Guideline(
                id=gid, agency_id=codes[code], title=title, category=list(GuidelineCategory)[0],
                item_type=ItemType(itype), source_url=f"https://example.test/{gid}",
                exam_refs=refs, exam_relevance=rel,
            ))
        await db.commit()
    return factory


def _client(factory):
    async def override():
        async with factory() as s:
            yield s
            await s.commit()

    app.dependency_overrides[get_db] = override
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


def test_default_view_and_overrides():
    factory = _run(_setup())

    async def go():
        async with _client(factory) as c:
            async def ids(q=""):
                r = await c.get("/guidelines" + q)
                assert r.status_code == 200, r.text
                return {x["id"] for x in r.json()}

            # 기본: 저관련도(과거판·위원회 결과·저장값 0.5) 숨김, 출제이력 있는 #4 는 보임
            assert await ids() == {1, 4, 5}
            assert await ids("?include_low=true") == {1, 2, 3, 4, 5, 6}
            assert await ids("?min_relevance=0") == {1, 2, 3, 4, 5, 6}
            assert await ids("?q=가명") == {2}  # 검색은 거르지 않음
            # 저장된 값이 있으면 그 값을 쓴다 (#6 은 제목만 보면 높지만 0.5 로 저장됨)
            assert 6 not in await ids("?item_type=guideline")
            r = await c.get("/guidelines?sort_by=relevance&include_low=true")
            scores = [x["exam_relevance"] for x in r.json()]
            assert scores == sorted(scores, reverse=True)

    try:
        _run(go())
    finally:
        app.dependency_overrides.clear()


def test_rule_exclusion_and_restore():
    factory = _run(_setup())

    async def go():
        async with factory() as db:
            g3 = await db.get(Guideline, 3)
            g4 = await db.get(Guideline, 4)
            rule = match_noise_rule(g3.title, "KCC", "announcement")
            assert rule is not None
            assert match_noise_rule(g4.title, "KCC", "announcement", g4.exam_refs) is None
            await exclude_guideline(
                db, g3, rule.category, note=note_for(rule), stage=NOISE_RULE_STAGE
            )
            await db.commit()
            decision = (await db.execute(
                CrawlDecision.__table__.select()
            )).mappings().one()
            assert decision["stage"] == NOISE_RULE_STAGE
            assert g3.excluded_at is not None and g3.exclusion_note.startswith("noise_rule:")

            await restore_guideline(db, g3)
            await db.commit()
            assert g3.excluded_at is None
            left = (await db.execute(CrawlDecision.__table__.select())).all()
            assert left == []  # 규칙 판정 기록도 지워진다

    _run(go())
