"""활성 잡음 규칙 — 사람이 검토 없이 제외해도 되는, 범주가 분명한 항목.

시험 관련도 점수(relevance.py)는 '내리기'만 한다. 여기 규칙은 그보다 강하게
'제외'한다. 그래서 범주가 의심의 여지 없이 분명한 것만 둔다:

- 금융위 혁신금융서비스 지정·신청 공고, 인허가성 공고(등록·말소·폐업·부수업무 신고 수리)
- 방통위 '제NN차 위원회 결과'
- 방송 정책·광고·지역방송류
- 홍보·간담회·설명회·토론회·주의 당부류 (발표·공고 유형만)

원칙:
- 행은 지우지 않는다. excluded_at + exclusion_category 로 숨기고,
  exclusion_note 에 'noise_rule:<id>' 를 남겨 규칙 단위로 되돌릴 수 있게 한다.
- 출제 이력(exam_refs)이 있는 항목은 어떤 규칙에도 걸리지 않는다.
- 크롤 시점(guideline_sync)과 기존 행 일괄 적용(scripts/apply_noise_rules.py)이
  같은 match_noise_rule() 을 쓴다.

규칙을 넓히기 전에 `python scripts/apply_noise_rules.py --dry-run` 으로
규칙별 적중 목록을 보고, 잘못 걸리는 제목이 없을 때만 추가한다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.models.guideline import ExclusionCategory

NOTE_PREFIX = "noise_rule:"
STAGE = "noise_rule"  # app.services.exclusion.NOISE_RULE_STAGE 와 같은 값


@dataclass(frozen=True)
class NoiseRule:
    id: str
    pattern: re.Pattern
    category: ExclusionCategory
    agencies: frozenset[str] | None = None   # None 이면 모든 기관
    item_types: frozenset[str] | None = None  # None 이면 모든 유형
    description: str = ""


def _r(p: str) -> re.Pattern:
    return re.compile(p)


NOISE_RULES: tuple[NoiseRule, ...] = (
    NoiseRule(
        id="fsc_innovative_finance",
        pattern=_r(r"혁신금융서비스|지정대리인"),
        category=ExclusionCategory.NON_IT,
        agencies=frozenset({"FSC"}),
        description="금융위 혁신금융서비스 지정·신청 공고, 지정대리인 심사",
    ),
    NoiseRule(
        id="fsc_license_notice",
        pattern=_r(
            r"전자금융업\s*(등록|변경)|등록\s*말소|부수업무\s*신고\s*수리|"
            r"폐업\s*사실\s*공고|변경등록사항\s*공고|지정\s*취소\s*공고"
        ),
        category=ExclusionCategory.NON_IT,
        agencies=frozenset({"FSC"}),
        description="금융위 인허가성 공고 (등록·말소·폐업·부수업무 신고 수리)",
    ),
    NoiseRule(
        id="kcc_committee_result",
        pattern=_r(r"제\s*\d+\s*차\s*위원회\s*결과"),
        category=ExclusionCategory.PLAN_REPORT,
        agencies=frozenset({"KCC"}),
        description="방통위 '제NN차 위원회 결과'",
    ),
    NoiseRule(
        id="kcc_broadcast_policy",
        pattern=_r(
            r"방송광고|중간광고|지역방송|장애인방송|수어통역방송|방송채널사용사업자|"
            r"재허가|재승인|홈쇼핑|시청권"
        ),
        category=ExclusionCategory.NON_IT,
        agencies=frozenset({"KCC"}),
        description="방송 정책·광고·지역방송류",
    ),
    NoiseRule(
        id="promo_event",
        pattern=_r(r"간담회|설명회|토론회|당부|홍보"),
        category=ExclusionCategory.EDUCATION_PROMO,
        item_types=frozenset({"announcement"}),
        description="홍보·간담회·설명회·토론회·주의 당부 (발표·공고 유형만)",
    ),
)

_BY_ID = {r.id: r for r in NOISE_RULES}


def match_noise_rule(
    title: str,
    agency_code: str | None,
    item_type: str | None,
    exam_refs: str | None = None,
) -> NoiseRule | None:
    """제목이 걸리는 첫 번째 활성 규칙 (없으면 None). 출제 이력 항목은 항상 None."""
    if (exam_refs or "").strip():
        return None
    code = (agency_code or "").upper()
    itype = getattr(item_type, "value", item_type) or ""
    for rule in NOISE_RULES:
        if rule.agencies is not None and code not in rule.agencies:
            continue
        if rule.item_types is not None and itype not in rule.item_types:
            continue
        if rule.pattern.search(title or ""):
            return rule
    return None


def note_for(rule: NoiseRule) -> str:
    return f"{NOTE_PREFIX}{rule.id} — {rule.description}"


def rule_id_from_note(note: str | None) -> str | None:
    """exclusion_note 에서 규칙 id 를 꺼낸다 (규칙 제외가 아니면 None)."""
    if not note or not note.startswith(NOTE_PREFIX):
        return None
    rid = note[len(NOTE_PREFIX):].split(" ", 1)[0]
    return rid if rid in _BY_ID else rid or None
