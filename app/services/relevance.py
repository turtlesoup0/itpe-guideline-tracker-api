"""시험 관련도(exam_relevance) 점수 — 잡음은 지우지 않고 아래로 내린다.

목록에 공고·보도·행정 일반이 섞이면 꼭 읽어야 할 가이드라인이 묻힌다.
제목·유형·기관·출제이력만으로 점수를 매겨, 기본 목록(GET /guidelines)은
DEFAULT_MIN_RELEVANCE 이상만 보여준다. 행은 그대로 있고
`include_low=true` 또는 `min_relevance=0` 이면 전체가 보인다.

가중치는 WEIGHTS 한 곳에만 있다. 바꿀 때는
`python scripts/recompute_relevance.py --dry-run` 으로 분포를 먼저 본다.
임계값 선택 근거 (2026-12-15 라이브 목록 활성 533건 → 활성 잡음 규칙 48건 제외 후
485건 + 기출 시드 신규 10건, 기출 연결 = scripts/match_exam_refs.py 리포트 17건/11문서,
exam_refs 가산 없이 평가):

  가이드라인 하한 | 가이드라인 목록 | 공고 하한 | 공고 목록 | 합계 | 기출 문서 | 기출 항목
  5.0          | 210           | 4.0     | 24      | 234 | 11/11   | 11/17
  6.0          | 154           | 4.0     | 24      | 178 | 11/11   | 11/17
  6.5 (채택)    | 149           | 4.0 (채택)| 24      | 173 | 11/11   | 11/17
  7.0          | 148           | 4.5     | 5       | 153 | 11/11   | 11/17
  7.5          | 68            | 4.0     | 24      | 92  | 4/11    | 5/17

  하한 아래로 내려간 기출 연결 항목 6건은 같은 문서의 과거판 5건([과거 안내서]
  #526·#527·#529·#534·#542)과 영문 요약본 #78 이고, 각 문서의 현행판은 목록에 남는다.
  가이드라인 화면(/guidelines?item_type=guideline)은 목표 100~150 안, 공고 화면은 24건.
"""

from __future__ import annotations

import re

WEIGHTS: dict = {
    # 실제 문서(PDF 본문)가 발표·공고보다 시험에 직접 쓰인다
    "item_type": {"guideline": 3.0, "announcement": 0.0},
    # 기관 사전확률 — 기출이 주로 인용하는 기관일수록 높다
    "agency": {
        "PIPC": 1.0, "KISA": 1.5, "NIS": 1.5, "MSIT": 1.0, "NIA": 1.5,
        "MOIS": 1.0, "TTA": 0.5, "SPRI": 0.5, "FSI": 1.0,
        "KCC": -1.0, "FSC": -1.0,
    },
    # 문서 유형을 나타내는 제목 토큰 (한 번만 가산)
    "positive": 2.0,
    "positive_re": (
        r"가이드라인|가이드|안내서|지침|고시|기준|매뉴얼|메뉴얼|프레임워크|"
        r"참조\s*모델|표준|해설서|규격|체크리스트|점검표|방법론"
    ),
    # 시험 범위 주제어 (한 번만 가산)
    "topic": 1.0,
    "topic_re": (
        r"개인정보|가명|익명|마이데이터|보안|암호|인증|클라우드|인공지능|AI|"
        r"데이터|소프트웨어|SW|정보시스템|정보화|전자정부|감리|망|제로\s*트러스트|"
        r"공급망|취약점|침해|사이버|디지털|영향평가|영상정보|생체|정보주체|"
        r"기반시설|정보자원|프라이버시|ISP|ISMP|시큐어\s*코딩|개발\s*보안|위치정보|"
        r"정보통신서비스|관제|규모\s*산정|대가\s*산정|SaaS"
    ),
    # 행사·행정·인허가성 제목 (한 번만 감산)
    "negative": -3.0,
    "negative_re": (
        r"지정|등록|말소|폐업|신고\s*수리|위원회\s*결과|설명회|간담회|개최|토론회|"
        r"당부|주의|홍보|모집|공모|시상|포럼|세미나|캠페인|업무협약|MOU|"
        r"채용|입찰|사전규격|회계감사|접속\s*차단|영업"
    ),
    # 개정 전 판 — 같은 문서의 현행판이 따로 있으므로 기본 목록에서 뺀다
    # (기출 연결 리포트에서도 과거판은 항상 현행판과 함께 걸린다)
    "past_version": -3.0,
    "past_version_re": r"\[과거\s*안내서\]",
    # 부속·파생 자료 — 본문 문서가 따로 있다
    "derivative": -1.5,
    "derivative_re": (
        r"우수사례집|질의응답|신청\s*관련\s*양식|의견수렴|요약본\s*\(|영문판"
    ),
    # 행정 일반 (MOIS 등) — IT 시험 범위 밖
    "admin": -2.0,
    "admin_re": (
        r"기록관리|전자증명서|행정정보|본인정보|본인에\s*관한|코드표준화|영상회의|"
        r"인터넷전화|플러그인|통합관제|스마트빌리지|스마트워크|재난문자|모바일\s*신분증|"
        r"기업확인서|중대범죄수사청|중수청|민원"
    ),
    # 출제 이력이 있으면 무조건 위로
    "exam_refs": 10.0,
}

# 유형별 기본 하한. 발표·공고는 item_type 가중치(0)만큼 척도가 낮아 따로 둔다
# — 하나로 묶으면 공고 화면(/announcements)이 통째로 빈다.
DEFAULT_MIN_RELEVANCE: dict[str, float] = {"guideline": 6.5, "announcement": 4.0}

_POS = re.compile(WEIGHTS["positive_re"], re.IGNORECASE)
_TOPIC = re.compile(WEIGHTS["topic_re"])
_NEG = re.compile(WEIGHTS["negative_re"])
_PAST = re.compile(WEIGHTS["past_version_re"])
_DERIV = re.compile(WEIGHTS["derivative_re"])
_ADMIN = re.compile(WEIGHTS["admin_re"])


def score(
    title: str,
    item_type: str | None,
    agency_code: str | None,
    exam_refs: str | None = None,
) -> float:
    """관련도 점수 (순수 함수). 높을수록 시험에 가깝다."""
    w = WEIGHTS
    itype = getattr(item_type, "value", item_type) or ""
    title = title or ""
    s = w["item_type"].get(itype, 0.0)
    s += w["agency"].get((agency_code or "").upper(), 0.0)
    if _POS.search(title):
        s += w["positive"]
    if _TOPIC.search(title):
        s += w["topic"]
    if _NEG.search(title):
        s += w["negative"]
    if _PAST.search(title):
        s += w["past_version"]
    if _DERIV.search(title):
        s += w["derivative"]
    if _ADMIN.search(title):
        s += w["admin"]
    if (exam_refs or "").strip():
        s += w["exam_refs"]
    return round(s, 2)


def threshold_for(
    item_type: str | None,
    min_relevance: float | None,
    include_low: bool,
    excluded: bool,
    q: str | None,
) -> float | None:
    """이 항목에 적용할 관련도 하한 (None 이면 거르지 않음).

    - include_low=true → 전체
    - min_relevance 를 직접 주면 유형과 무관하게 그 값 (0 이하면 전체)
    - 제외 항목 조회(excluded=true)와 제목 검색(q)은 '찾기'이므로 거르지 않는다
    - 그 외 기본 목록은 유형별 DEFAULT_MIN_RELEVANCE
    """
    if include_low:
        return None
    if min_relevance is not None:
        return min_relevance if min_relevance > 0 else None
    if excluded or (q and q.strip()):
        return None
    itype = getattr(item_type, "value", item_type) or "guideline"
    return DEFAULT_MIN_RELEVANCE.get(itype, DEFAULT_MIN_RELEVANCE["guideline"])


def passes_default_view(score_value: float, item_type: str | None) -> bool:
    """기본 목록(파라미터 없음)에 보이는가."""
    t = threshold_for(item_type, None, False, False, None)
    return t is None or score_value >= t


def threshold_curve(
    scores: list[tuple[int, float]],
    exam_ids: set[int],
    thresholds: list[float],
) -> list[dict]:
    """임계값별 (표시 건수, 기출 항목 보존 수) — 가중치 조정 시 판단 근거."""
    out = []
    for t in thresholds:
        shown = {i for i, s in scores if s >= t}
        out.append({
            "threshold": t,
            "shown": len(shown),
            "exam_kept": len(shown & exam_ids),
            "exam_total": len(exam_ids),
        })
    return out
