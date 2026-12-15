"""신규 크롤 소스 목록 파싱 테스트 — 2026-12-15 실제 페이지 구조를 축약한 HTML 픽스처.

각 픽스처의 첫 행은 실제 페이지에서 잘라 온 그대로(공백만 정리)이고, 둘째 행은
같은 페이지 목록에 있던 실제 제목으로 구조를 복제해 만든 것이다(bcIdx·날짜는 가공).

NIA 정보시스템 감리자료실(cbIdx=99860), KOSA SW사업 대가 자료실(cbIdx=276).
레지스트리 셀렉터가 그대로 제목·URL·날짜를 뽑는지 확인한다(네트워크 불필요).
"""

from datetime import date

from app.crawlers.bbs import BbsCrawler
from app.crawlers.registry import AGENCY_SEEDS

NIA_99860 = (
    '<div class="board_type01"> <ul> <li class=""> <a href="#view" '
    "onclick=\"doBbsFView('99860','28959','16010100','28959');return false;\" "
    'title="정보시스템감리 대가 산정계산기(엑셀) 공지(2026.1.)-첨부파일 있음"> '
    '<i aria-hidden="true"> <span class="subject searchItem"> 정보시스템감리 대가 산정계산기(엑셀) '
    '공지(2026.1.) <em><i class="file_icon" title="첨부파일 있음"><span class="hiddenTxt">'
    '첨부파일 있음</span></i></em> </span> <span class="src"> <em>2026.01.05</em> '
    "<em>조회수&nbsp;5688</em> </span> </i> </a> </li> "
    '<li class=""> <a href="#view" '
    "onclick=\"doBbsFView('99860','25001','16010100','25001');return false;\" "
    'title="지능정보기술 감리 실무 가이드-첨부파일 없음"> <i aria-hidden="true"> '
    '<span class="subject searchItem"> 지능정보기술 감리 실무 가이드 </span> '
    '<span class="src"> <em>2023.02.10</em> <em>조회수&nbsp;100</em> </span> </i> </a> </li>'
    "</ul></div>"
)

KOSA_276 = (
    '<table><tbody><tr class="notice"><td class="left">'
    '<a href="/site/sw/ex/board/View.do?cbIdx=276&bcIdx=67053&searchExt1=" >'
    '<span class="bbsNotiBadge">공지</span>'
    '<span class="bbsSubjectText">[참고] 인공지능(AI)사업 대가산정 참고자료(안)</span></a>'
    '<span class="bbsRowMeta"><span class="bbsRowDate">2026-11-24</span>'
    '<span class="bbsRowCount">조회 2,487</span></span></td>'
    '<td class="colKind_FILE_CONT"><span class="bbsFileMark"></span></td></tr>'
    '<tr><td class="left"><a href="/site/sw/ex/board/View.do?cbIdx=276&bcIdx=67052&searchExt1=" >'
    '<span class="bbsSubjectText">[사업대가] SW사업 대가산정 가이드(2026년 개정판)</span></a>'
    '<span class="bbsRowMeta"><span class="bbsRowDate">2026-11-24</span></span></td></tr>'
    "</tbody></table>"
)


def _target(url_part: str):
    for seed in AGENCY_SEEDS:
        for t in seed.targets:
            if url_part in t.url:
                return seed.code, t
    raise AssertionError(url_part)


def _crawler(code, t) -> BbsCrawler:
    return BbsCrawler(
        agency_code=code, base_url=t.url, list_selector=t.list_selector,
        title_selector=t.title_selector, date_selector=t.date_selector,
        link_selector=t.link_selector, pagination_param=t.pagination_param,
        keyword_filter=t.keyword_filter,
    )


def test_nia_audit_board_parses():
    code, t = _target("cbIdx=99860")
    assert code == "NIA"
    items = _crawler(code, t)._extract_items_from_html(NIA_99860, t.url)
    assert [i.title for i in items] == [
        "정보시스템감리 대가 산정계산기(엑셀) 공지(2026.1.)",
        "지능정보기술 감리 실무 가이드",  # '-첨부파일 없음' 접미사도 제거
    ]
    assert items[1].url.endswith("View.do?cbIdx=99860&bcIdx=25001")
    assert items[0].published_date == date(2026, 1, 5)
    assert items[1].keyword_matched is True


def test_kosa_price_board_parses():
    code, t = _target("cbIdx=276")
    assert code == "MSIT"
    items = _crawler(code, t)._extract_items_from_html(KOSA_276, t.url)
    assert [i.title for i in items] == [
        "[참고] 인공지능(AI)사업 대가산정 참고자료(안)",
        "[사업대가] SW사업 대가산정 가이드(2026년 개정판)",
    ]
    assert items[1].url == (
        "https://www.sw.or.kr/site/sw/ex/board/View.do?cbIdx=276&bcIdx=67052&searchExt1="
    )
    assert items[1].published_date == date(2026, 11, 24)
    assert all(i.keyword_matched for i in items)


def test_sync_plan_adds_only_new_targets_of_known_agencies():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / "scripts" / "sync_crawl_configs.py"
    spec = importlib.util.spec_from_file_location("sync_crawl_configs", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    existing = {
        (s.code, t.url) for s in AGENCY_SEEDS for t in s.targets
        if "cbIdx=99860" not in t.url and "cbIdx=276" not in t.url
    }
    known = {s.code for s in AGENCY_SEEDS}
    missing = mod.plan_missing_configs(AGENCY_SEEDS, existing, known)
    assert sorted((c, t.label) for c, t in missing) == [
        ("MSIT", "SW사업 대가산정 자료실 (KOSA)"),
        ("NIA", "정보시스템 감리자료실"),
    ]
    # 재실행 시 아무것도 추가하지 않는다
    assert mod.plan_missing_configs(
        AGENCY_SEEDS, existing | {(c, t.url) for c, t in missing}, known
    ) == []
    # DB 에 없는 기관은 건드리지 않는다
    assert mod.plan_missing_configs(AGENCY_SEEDS, existing, known - {"NIA"}) == [
        m for m in missing if m[0] != "NIA"
    ]
