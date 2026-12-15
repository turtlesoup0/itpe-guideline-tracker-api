"""활성 잡음 규칙 — 적중·비적중·보호 (순수 함수)."""

import importlib.util
import sys
from pathlib import Path

import pytest

from app.models.guideline import ExclusionCategory
from app.services.noise_rules import (
    NOISE_RULES,
    match_noise_rule,
    note_for,
    rule_id_from_note,
)

_path = Path(__file__).resolve().parent.parent / "scripts" / "apply_noise_rules.py"
_spec = importlib.util.spec_from_file_location("apply_noise_rules", _path)
apply_mod = importlib.util.module_from_spec(_spec)
sys.modules["apply_noise_rules"] = apply_mod
_spec.loader.exec_module(apply_mod)

# 2026-12-15 라이브 목록에서 가져온 실제 제목
HITS = [
    ("2026년 제10차 혁신금융서비스 지정 공고", "FSC", "announcement", "fsc_innovative_finance"),
    ("기획형 혁신금융서비스 지정 신청 공고", "FSC", "announcement", "fsc_innovative_finance"),
    ("부수업무 신고 수리(새한신용정보㈜)", "FSC", "announcement", "fsc_license_notice"),
    ("전자금융업 등록말소(㈜지마켓)", "FSC", "announcement", "fsc_license_notice"),
    ("본인신용정보관리업 폐업 사실 공고 - ㈜동양저축은행", "FSC", "announcement",
     "fsc_license_notice"),
    ("2026년 제57차 위원회 결과", "KCC", "announcement", "kcc_committee_result"),
    ("‘방송광고 일총량제·중간광고 확대’ 10월 시행", "KCC", "announcement",
     "kcc_broadcast_policy"),
    ("지역방송 지원계획, 현장과 함께 만든다", "KCC", "announcement", "kcc_broadcast_policy"),
    ("개인정보위, Java 보안 취약점 관련 개인정보 대량 유출 예방조치 당부N", "PIPC",
     "announcement", "promo_event"),
]

MISSES = [
    # 기관 범위 밖 / 유형 범위 밖 / IT 관련
    ("정보공유분석기관 지정 사항 공고", "FSC", "announcement"),
    ("「전자금융감독규정」일부개정고시", "FSC", "announcement"),
    ("방송미디어통신위원회 정보보안 관리지침", "KCC", "guideline"),
    ("「방송 분야 인공지능(AI) 활용 윤리원칙」 제정", "KCC", "announcement"),
    ("개인정보 보호법 및 시행령 2차 개정사항 안내서(2024.3.) 및 현장설명회", "PIPC", "guideline"),
    ("혁신금융서비스 지정 공고", "NIA", "announcement"),
    ("국정원, ‘지능형 전력망 사이버보안 가이드라인’ 발표", "NIS", "announcement"),
]


@pytest.mark.parametrize("title,code,itype,rule_id", HITS)
def test_hits(title, code, itype, rule_id):
    rule = match_noise_rule(title, code, itype)
    assert rule is not None and rule.id == rule_id


@pytest.mark.parametrize("title,code,itype", MISSES)
def test_misses(title, code, itype):
    assert match_noise_rule(title, code, itype) is None


def test_exam_refs_never_matched():
    assert match_noise_rule("2026년 제27차 위원회 결과", "KCC", "announcement", "138회") is None


def test_categories_are_existing_values():
    allowed = {ExclusionCategory.NON_IT, ExclusionCategory.EDUCATION_PROMO,
               ExclusionCategory.PLAN_REPORT}
    assert {r.category for r in NOISE_RULES} <= allowed


def test_note_roundtrip():
    for rule in NOISE_RULES:
        assert rule_id_from_note(note_for(rule)) == rule.id
    assert rule_id_from_note("사람이 쓴 메모") is None
    assert rule_id_from_note(None) is None


def test_plan_groups_by_rule_and_skips_protected():
    rows = [
        (1, "2026년 제27차 위원회 결과", "KCC", "announcement", None),
        (2, "2026년 제28차 위원회 결과", "KCC", "announcement", "137회 관리"),
        (3, "제로트러스트 가이드라인 2.0", "KISA", "guideline", None),
        (4, "2026년 제9차 혁신금융서비스 지정 공고", "FSC", "announcement", None),
    ]
    assert apply_mod.plan_noise_exclusions(rows) == {
        "kcc_committee_result": [1],
        "fsc_innovative_finance": [4],
    }
