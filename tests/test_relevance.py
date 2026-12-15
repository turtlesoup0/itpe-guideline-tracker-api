"""시험 관련도 점수·기본 목록 하한 (순수 함수)."""

from app.services.relevance import (
    DEFAULT_MIN_RELEVANCE,
    passes_default_view,
    score,
    threshold_curve,
    threshold_for,
)


def test_guideline_outranks_its_announcement():
    doc = score("국가 망 보안체계(N2SF) 보안가이드라인 1.0", "guideline", "NIS")
    news = score("국정원, 국가 망 보안체계 가이드라인 발표", "announcement", "NIS")
    assert doc > news


def test_noise_titles_fall_below_default():
    for title, itype, code in [
        ("2026년 제10차 혁신금융서비스 지정 공고", "announcement", "FSC"),
        ("2026년 제27차 위원회 결과", "announcement", "KCC"),
        ("개인정보위, 스마트 글래스 이용 시 유의사항 당부", "announcement", "PIPC"),
        ("2025년 행정안전부 기록관리기준표 고시", "guideline", "MOIS"),
    ]:
        assert not passes_default_view(score(title, itype, code), itype), title


def test_core_guidelines_pass_default():
    for title, code in [
        ("[현재 안내서] 가명정보 처리 가이드라인(2026.3. 개정)", "PIPC"),
        ("ISP·ISMP 수립 공통가이드(제9판) 배포", "NIA"),
        ("제로트러스트 가이드라인 2.0", "KISA"),
        ("정보시스템 감리기준(행정안전부고시)(제2021-4호)", "MOIS"),
    ]:
        assert passes_default_view(score(title, "guideline", code), "guideline"), title


def test_past_edition_ranks_below_current():
    cur = score("[현재 안내서] 가명정보 처리 가이드라인(2026.3. 개정)", "guideline", "PIPC")
    old = score("[과거 안내서] 가명정보 처리 가이드라인(2024.2.)", "guideline", "PIPC")
    assert cur > old


def test_exam_refs_always_visible():
    title, itype, code = ("2026년 제27차 위원회 결과", "announcement", "KCC")
    assert passes_default_view(score(title, itype, code, exam_refs="138회 관리"), itype)


def test_enum_item_type_accepted():
    from app.models.guideline import ItemType

    assert score("x 가이드라인", ItemType.GUIDELINE, "KISA") == score(
        "x 가이드라인", "guideline", "KISA"
    )


def test_threshold_for_params():
    default_g = DEFAULT_MIN_RELEVANCE["guideline"]
    assert threshold_for("guideline", None, False, False, None) == default_g
    assert threshold_for("announcement", None, False, False, None) == (
        DEFAULT_MIN_RELEVANCE["announcement"]
    )
    assert threshold_for("guideline", None, True, False, None) is None  # include_low
    assert threshold_for("guideline", 0, False, False, None) is None  # min_relevance=0
    assert threshold_for("guideline", -1, False, False, None) is None
    assert threshold_for("announcement", 7.0, False, False, None) == 7.0
    assert threshold_for("guideline", None, False, True, None) is None  # excluded 조회
    assert threshold_for("guideline", None, False, False, "가명") is None  # 검색
    assert threshold_for("guideline", None, False, False, "  ") == default_g


def test_threshold_curve():
    rows = [(1, 8.0), (2, 6.0), (3, 2.0)]
    curve = threshold_curve(rows, {2, 3}, [1.0, 5.0, 7.0])
    assert [(c["shown"], c["exam_kept"]) for c in curve] == [(3, 2), (2, 1), (1, 0)]
