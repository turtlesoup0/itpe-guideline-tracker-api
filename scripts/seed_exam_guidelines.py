"""
기출문제에서 언급된 고빈도 가이드라인 중 크롤링 미수집 항목을 수동 시드합니다.

멱등(upsert): 몇 번을 돌려도 중복을 만들지 않는다.
- 같은 기관 안에서 정규화 제목(normalize_title) 또는 정규화 URL이 같으면 기존 행으로 본다.
- 기존 행이 있으면 새로 만들지 않고 exam_refs 만 합친다(merge_exam_refs).
- 기존 행이 수집 제외 상태면 자동 복구하지 않고 경고만 출력한다(사람이 판단).
- exam_refs 가 채워진 행은 보호 항목이 된다(app/services/protection.py).

기관은 번호가 아니라 코드(PIPC, MSIT …)로 지정한다 — 기관 id 는 DB 시드 순서에
따라 달라질 수 있다.

사용법:
    cd itpe-guideline-tracker-api
    source .venv/bin/activate
    python scripts/seed_exam_guidelines.py --dry-run   # 계획만 출력
    python scripts/seed_exam_guidelines.py             # 실제 반영
"""

import argparse
import asyncio
import sys
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.services.guideline_sync import normalize_title  # noqa: E402
from app.services.protection import merge_exam_refs, split_exam_refs  # noqa: E402
from app.services.url_key import normalize_decision_url  # noqa: E402

# ── 기출 고빈도 미수집 가이드라인 시드 데이터 ─────────────
EXAM_GUIDELINES = [
    # ── 🔴 최우선 (최신 기출 2~3교시 출제) ──
    {
        "agency_code": "KCC",  # KCC (방송통신위원회)
        "title": "생성형 인공지능 서비스 이용자 보호 가이드라인",
        "category": "ai",
        "description": "생성형 AI 서비스 이용자 보호를 위한 4가지 기본원칙 + 6가지 실행방식. 138회 관리 2교시 출제.",
        "source_url": "https://www.korea.kr/briefing/pressReleaseView.do?newsId=156676724",
        "published_date": date(2025, 2, 28),
        "exam_refs": "138회 관리 2교시",
    },
    {
        "agency_code": "NIA",  # NIA
        "title": "공공부문 초거대 AI 도입·활용 가이드라인 v2.0",
        "category": "ai",
        "description": "공공부문 초거대AI 도입 원칙, 사전 고려사항, 보안통제항목, RAG 기술 도입방식. 134회 응용 2교시, 137회 관리 출제.",
        "source_url": "https://www.nia.or.kr/site/nia_kor/ex/bbs/View.do?cbIdx=99953&bcIdx=27985",
        "published_date": date(2025, 4, 16),
        "exam_refs": "134회 응용 2교시, 137회 관리",
    },
    {
        # 발행: KOSA. 크롤 소스(sw.or.kr cbIdx=276)가 MSIT 아래라 같은 기관이어야 판 매칭이 된다
        "agency_code": "MSIT",
        "title": "SW사업 대가산정 가이드 (2025년 개정판)",
        "category": "software",
        "description": "SW 사업 대가산정 방법 비교, AI 도입사업 대가체계, DevOps 대가기준 신설. 117~137회 거의 매 회차 출제 단골 주제.",
        "source_url": "https://www.sw.or.kr/site/sw/ex/board/View.do?cbIdx=276&bcIdx=63607",
        "published_date": date(2025, 8, 11),
        "exam_refs": "117~137회 다수 출제",
    },
    {
        "agency_code": "NIS",  # NIS
        "title": "국가 망 보안체계(N²SF) 보안가이드라인 1.0",
        "category": "info_security",
        "description": "국가 망 보안 체계 N2SF 보안통제항목 260여개, 정보서비스 모델 11개. 135회 응용, 137회 관리 출제.",
        "source_url": "https://www.ncsc.go.kr:4018/main/cop/bbs/selectBoardArticle.do?bbsId=Notification_main&nttId=218022",
        "published_date": date(2025, 9, 9),
        "exam_refs": "135회 응용, 137회 관리",
    },
    # ── 🟠 고우선 ──
    {
        "agency_code": "TTA",  # 주관: TTA (기관 등록 후 TTA 로 이동)
        "title": "AI 신뢰성 검인증(CAT 2.0) 가이드",
        "category": "ai",
        "description": "ISO/IEC 23894, 42001 기반 AI 신뢰성 인증 체계. 기능/성능 시험 강화, 기업규모별 차등 적용. 133회, 137회 관리 출제.",
        "source_url": "https://tta-trustworthy-ai.gitbook.io/cat/cat-2.0/aisystem",
        "published_date": date(2025, 4, 1),
        "exam_refs": "133회 관리 1교시, 137회 관리",
    },
    {
        "agency_code": "MSIT",  # MSIT
        "title": "인공지능 윤리기준 (3대 기본원칙 + 10대 핵심요건)",
        "category": "ai",
        "description": "인간 존엄성·사회 공공선·기술 합목적성 3대 원칙, 인권보장~투명성 10대 요건. 129~136회 다수 출제.",
        "source_url": "https://www.msit.go.kr/bbs/view.do?sCode=user&mPid=112&mId=113&bbsSeqNo=94&nttSeqNo=3179742",
        "published_date": date(2020, 12, 23),
        "exam_refs": "129회 관리, 131회 관리, 136회 관리",
    },
    {
        "agency_code": "NIA",  # NIA
        "title": "정보시스템 운영 및 유지보수 감리 점검 가이드 Ver.2.0",
        "category": "e_gov",
        "description": "정보시스템 감리기준(행안부 고시) 제24조 근거. 운영 16개 + 유지보수 34개 점검분야. 137회 관리 출제.",
        "source_url": "https://www.nia.or.kr/site/nia_kor/ex/bbs/View.do?cbIdx=99860&bcIdx=19572",
        "published_date": date(2022, 1, 1),
        "exam_refs": "137회 관리",
    },
    {
        "agency_code": "MSIT",  # MSIT
        "title": "소프트웨어사업 영향평가 가이드라인",
        "category": "software",
        "description": "소프트웨어진흥법 제43조 근거. 대상기관, 평가체계, 평가항목 규정. 128회 응용 1교시, 132회 응용, 137회 응용 출제.",
        "source_url": "https://www.nipa.kr/home/2-8/8899",
        "published_date": date(2021, 12, 1),
        "exam_refs": "128회 응용, 132회 응용, 137회 응용",
    },
    # ── 🟠 국제 표준이지만 기출 고빈도 ──
    {
        "agency_code": "KISA",  # KISA (보안 분야 국제 기준)
        "title": "OWASP Top 10 for LLM Applications 2025",
        "category": "info_security",
        "description": "LLM 애플리케이션 보안 취약점 Top 10 (Prompt Injection ~ Unbounded Consumption). 136회 관리, 137회 응용 출제.",
        "source_url": "https://genai.owasp.org/resource/owasp-top-10-for-llm-applications-2025/",
        "published_date": date(2025, 1, 1),
        "exam_refs": "136회 관리, 137회 응용",
    },
    # ── 🟡 중요도 보통이지만 기출 반복 ──
    {
        "agency_code": "KISA",  # KISA
        "title": "클라우드 보안인증제도(CSAP) 가이드",
        "category": "cloud",
        "description": "공공부문 민간 클라우드 서비스 보안인증 절차, SaaS/PaaS/IaaS 평가기준. 128회 관리, 129회 응용, 134회 응용 출제.",
        "source_url": "https://isms.kisa.or.kr/main/csap/intro/",
        "published_date": date(2024, 1, 1),
        "exam_refs": "128회 관리, 129회 응용, 134회 응용",
    },
    {
        "agency_code": "NIA",  # NIA
        "title": "지능정보기술 감리 실무 가이드",
        "category": "ai",
        "description": "빅데이터, AI, 클라우드 등 지능정보기술 사업의 단계별 감리 점검항목. 130회 관리, 134회 응용 출제.",
        "source_url": "https://www.nia.or.kr/site/nia_kor/ex/bbs/List.do?cbIdx=99860",
        "published_date": date(2023, 2, 1),
        "exam_refs": "130회 관리, 134회 응용",
    },
]


# ── 계획 (DB 없이 테스트 가능한 순수 함수) ─────────────────


@dataclass
class ExistingRow:
    id: int
    agency_code: str
    title: str
    source_url: str | None
    exam_refs: str | None
    excluded: bool = False


@dataclass
class SeedAction:
    kind: str  # "create" | "update_refs" | "noop"
    item: dict
    existing_id: int | None = None
    new_exam_refs: str | None = None
    warning: str | None = None


def _title_key(title: str) -> str:
    # NFKC: 'N²SF' 와 'N2SF' 처럼 호환 문자만 다른 제목을 같은 문서로 본다
    return normalize_title(unicodedata.normalize("NFKC", title))


def _same_document(item: dict, row: ExistingRow) -> bool:
    if row.agency_code != item["agency_code"]:
        url_a = normalize_decision_url(item.get("source_url"))
        url_b = normalize_decision_url(row.source_url)
        # 다른 기관이어도 같은 원문 URL이면 같은 문서
        return bool(url_a) and url_a == url_b
    if _title_key(row.title) == _title_key(item["title"]):
        return True
    url_a = normalize_decision_url(item.get("source_url"))
    return bool(url_a) and url_a == normalize_decision_url(row.source_url)


def plan_seed(items: list[dict], existing: list[ExistingRow]) -> list[SeedAction]:
    """시드 항목별로 생성/출제이력 갱신/변경없음을 결정한다."""
    actions: list[SeedAction] = []
    for item in items:
        match = next((r for r in existing if _same_document(item, r)), None)
        if match is None:
            refs = merge_exam_refs(item["exam_refs"])
            actions.append(SeedAction("create", item, new_exam_refs=refs))
            continue
        merged = merge_exam_refs(match.exam_refs, item["exam_refs"])
        warning = "수집 제외 상태 — 필요하면 /restore 로 되돌리세요" if match.excluded else None
        unchanged = split_exam_refs(merged) == split_exam_refs(match.exam_refs)
        kind = "noop" if unchanged else "update_refs"
        actions.append(SeedAction(kind, item, match.id, merged, warning))
    return actions


async def main(dry_run: bool) -> None:
    from app.db.session import async_session_factory
    from app.models.agency import Agency
    from app.models.guideline import Guideline, GuidelineCategory, GuidelineVersion

    async with async_session_factory() as db:
        agencies = {a.code: a.id for a in (await db.execute(select(Agency))).scalars()}
        missing = sorted({i["agency_code"] for i in EXAM_GUIDELINES} - agencies.keys())
        if missing:
            raise SystemExit(f"DB에 없는 기관 코드: {missing} — /agencies/seed 먼저 실행")
        code_of = {v: k for k, v in agencies.items()}

        rows = (await db.execute(select(Guideline))).scalars().all()
        existing = [
            ExistingRow(
                id=g.id, agency_code=code_of.get(g.agency_id, "?"), title=g.title,
                source_url=g.source_url, exam_refs=g.exam_refs,
                excluded=g.excluded_at is not None,
            )
            for g in rows
        ]
        by_id = {g.id: g for g in rows}

        actions = plan_seed(EXAM_GUIDELINES, existing)
        for a in actions:
            tag = {"create": "CREATE", "update_refs": "UPDATE", "noop": "SKIP  "}[a.kind]
            ref = f" ← #{a.existing_id}" if a.existing_id else ""
            print(f"  {tag} {a.item['title'][:55]}{ref}  [{a.new_exam_refs}]")
            if a.warning:
                print(f"         ⚠ {a.warning}")

        if dry_run:
            print("\n(dry-run: 반영하지 않음)")
            return

        for a in actions:
            if a.kind == "update_refs":
                by_id[a.existing_id].exam_refs = a.new_exam_refs
            elif a.kind == "create":
                item = a.item
                guideline = Guideline(
                    agency_id=agencies[item["agency_code"]],
                    title=item["title"],
                    category=GuidelineCategory(item["category"]),
                    description=item["description"],
                    source_url=item["source_url"],
                    exam_refs=a.new_exam_refs,
                )
                db.add(guideline)
                await db.flush()
                db.add(GuidelineVersion(
                    guideline_id=guideline.id,
                    version_label=None,
                    published_date=item["published_date"],
                    detected_at=datetime.now(),
                    change_summary=f"기출 참조 수동 시드 ({item['exam_refs']})",
                ))

        await db.commit()
        kinds = ("create", "update_refs", "noop")
        counts = {k: sum(1 for a in actions if a.kind == k) for k in kinds}
        print(f"\nDone: {counts}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="계획만 출력하고 반영하지 않음")
    asyncio.run(main(parser.parse_args().dry_run))
