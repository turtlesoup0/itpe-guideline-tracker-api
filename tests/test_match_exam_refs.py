"""기출 ↔ 가이드라인 매칭 규칙 테스트 (scripts/match_exam_refs.py)."""

import importlib.util
import sys
from pathlib import Path

_P = Path(__file__).resolve().parent.parent / "scripts" / "match_exam_refs.py"
_spec = importlib.util.spec_from_file_location("match_exam_refs", _P)
m = importlib.util.module_from_spec(_spec)
sys.modules["match_exam_refs"] = m  # dataclass 가 모듈을 찾을 수 있게
_spec.loader.exec_module(m)


def test_extract_prefers_guideline_links():
    t = "[[AI 학습 데이터 구축안내서]] 에 대하여 [[합성 데이터 (Synthetic data)]] 설명"
    assert m.extract_phrases(t) == ["AI 학습 데이터 구축안내서"]


def test_extract_from_plain_text():
    t = "2024 년 2 월에 가명정보 처리 가이드라인 이 개정되었다. 다음을 설명하시오."
    [p] = m.extract_phrases(t)
    assert p.endswith("가명정보 처리 가이드라인")


def test_versioned_titles_match():
    assert m.is_match(
        "가명정보처리 가이드라인 ('26.03)", "[현재 안내서] 가명정보 처리 가이드라인(2026.3. 개정)"
    )
    assert m.is_match(
        "국가 망 보안체계 보안 가이드라인", "국가 망 보안체계(N2SF) 보안가이드라인 1.0"
    )


def test_generic_or_different_documents_do_not_match():
    # 짧은 일반 문구는 버린다
    assert not m.is_match("보안 가이드라인", "SW 공급망 보안 가이드라인 1.0")
    # 같은 단어 일부만 겹치는 다른 문서
    assert not m.is_match(
        "스마트도시 개인정보 보호 안내서",
        "[과거 안내서] 개인정보 보호 가이드라인(약국편)(2020.12.개정)",
    )
    assert not m.is_match(
        "AI 학습 데이터 구축안내서",
        "[AI@Data Report 2025-4호] 추론형 AI 모델과 데이터 품질관리",
    )


def test_report_counts_and_candidates():
    q = [m.Question("140회 응용", "1-12", "x", ["가명정보처리 가이드라인 ('26.03)"]),
         m.Question("139회 관리", "3-6", "y", ["AI 학습 데이터 구축안내서"])]
    g = [{"id": 2, "title": "[현재 안내서] 가명정보 처리 가이드라인(2026.3. 개정)"}]
    rep = m.build_report(q, g)
    assert rep["phrases"] == 2 and rep["matched"] == 1 and rep["coverage"] == 0.5
    assert rep["exam_refs_candidates"] == {2: "140회 응용"}
    assert rep["unmatched"][0][2] == "AI 학습 데이터 구축안내서"
