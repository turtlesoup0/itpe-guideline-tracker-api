"""금융위 보도자료 중복 버전 회귀 테스트.

버그: 같은 금융위 보도자료에 매일 새 버전이 붙었다(11/17~11/21 하루 1개씩).
  1) 게시물이 목록 2페이지로 밀리면 링크의 curPage 만 바뀌어 URL 일치 검사를 비껴감
  2) 게시물 번호가 경로(/no010101/88133)에 있어 콘텐츠 지문이 None
  3) ul/li 목록이라 날짜를 못 읽어 published_date = 크롤한 날 → 날짜 fallback도 통과
"""

from datetime import date

from app.crawlers.bbs import BbsCrawler
from app.services.guideline_sync import _url_key, content_fingerprint
from app.services.url_key import normalize_decision_url

Q = "?srchCtgry=&curPage={page}&srchKey=&srchText=&srchBeginDt=&srchEndDt="
FSC_P1 = "https://www.fsc.go.kr/no010101/88133" + Q.format(page=1)
FSC_P2 = "https://www.fsc.go.kr/no010101/88133" + Q.format(page=2)

# 실제 금융위 목록 마크업(2026-11-21)을 줄인 것
FSC_LIST_HTML = """
<div class="board-list-wrap"><ul>
  <li><div class="inner">
    <div class="count">15475</div>
    <div class="cont">
      <div class="subject">
        <a href="/no010101/88162?srchCtgry=&curPage=1&srchKey=&srchText=&srchBeginDt=&srchEndDt="
           title="t">全금융권이 IT자산 식별·관리를 의무화하겠습니다.</a>
      </div>
      <div class="info"><span>담당부서 : 금융안전과</span><span>조회수 : 16419</span></div>
      <div class="file"><div class="file-list">
        <a href="/comm/getFile?srvcId=BBSTY1&amp;upperNo=88162&amp;fileTy=ATTACH&amp;fileNo=2">
          <span class="name">261117(보도자료) ….pdf</span></a>
      </div></div>
    </div>
    <div class="day">2026-11-18</div>
  </div></li>
</ul></div>
"""


def test_page_shift_keeps_same_url_key():
    assert _url_key(FSC_P1) == _url_key(FSC_P2)
    assert _url_key(FSC_P1) == "https://www.fsc.go.kr/no010101/88133"


def test_decision_cache_key_ignores_list_context():
    assert normalize_decision_url(FSC_P1) == normalize_decision_url(FSC_P2)


def test_distinct_fsc_posts_stay_distinct():
    other = FSC_P1.replace("88133", "88134")
    assert _url_key(FSC_P1) != _url_key(other)
    assert content_fingerprint(None, FSC_P1) != content_fingerprint(None, other)


def test_fsc_path_post_id_fingerprint():
    fp1 = content_fingerprint(None, FSC_P1)
    assert fp1 == "path:no010101/88133"
    assert content_fingerprint(None, FSC_P2) == fp1
    # 다른 게시판(고시·훈령)의 같은 번호와는 구분
    assert content_fingerprint(None, "https://www.fsc.go.kr/po040200/88133") != fp1


def test_non_fsc_fingerprint_unchanged():
    assert content_fingerprint(None, "https://www.kisa.or.kr/401/form?postSeq=3736") is None
    assert content_fingerprint(None, "https://x.go.kr/view?nttNo=42") == "seq:42"


def test_fsc_list_date_parsed_with_day_selector():
    crawler = BbsCrawler(
        "FSC",
        "https://www.fsc.go.kr/no010101",
        list_selector=".board-list-wrap > ul > li",
        title_selector=".subject a",
        date_selector=".day",
        pagination_param="curPage",
    )
    items = crawler._extract_items_from_html(
        FSC_LIST_HTML, "https://www.fsc.go.kr/no010101?curPage=1"
    )
    assert len(items) == 1
    assert items[0].published_date == date(2026, 11, 18)
    assert items[0].url.startswith("https://www.fsc.go.kr/no010101/88162")


def test_fsc_registry_targets_have_date_selector():
    from app.crawlers.registry import AGENCY_SEEDS

    fsc = next(s for s in AGENCY_SEEDS if s.code == "FSC")
    bbs = [t for t in fsc.targets if t.source_type == "bbs_list"]
    assert bbs and all(t.date_selector == ".day" for t in bbs)


def _sync_same_post_daily(monkeypatch, urls, published):
    """이미 수집된 문서와 제목이 같은 '다른 게시물'을 며칠 연속 수집했을 때의 버전 수."""
    from types import SimpleNamespace

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.crawlers.base import CrawledItem
    from app.models import Agency, Guideline, GuidelineVersion
    from app.models.base import Base
    from app.services import guideline_sync, llm_classifier

    monkeypatch.setattr(
        llm_classifier, "classify_with_llm_sync",
        lambda **_: SimpleNamespace(is_guideline=True, confidence="high", reason="t"),
    )
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    title = "금융권 AI 보안 가이드라인 개정"
    with Session(engine) as db:
        agency = Agency(code="FSC", name="금융위원회", short_name="금융위",
                        homepage_url="https://www.fsc.go.kr")
        db.add(agency)
        db.flush()
        g = Guideline(agency_id=agency.id, title=title, category="OTHER", source_url=FSC_P1)
        g.category = list(type(g).category.type.enum_class)[0]
        g.versions.append(GuidelineVersion(published_date=date(2026, 11, 1)))
        db.add(g)
        db.commit()
        for url, day in zip(urls, published):
            item = CrawledItem(title=title, url=url)
            item.published_date = day
            guideline_sync.sync_crawl_results_sync(
                agency_id=agency.id, items=[item], db=db, config_label="보도자료",
                agency_name="금융위원회", config_item_type="announcement", agency_code="FSC",
            )
            db.commit()
        return db.query(GuidelineVersion).count()


def test_merged_other_post_adds_one_version_only(monkeypatch):
    """같은 문서로 묶인 다른 게시물은 URL·지문이 저장되지 않아 매일 새로 보인다."""
    other = FSC_P1.replace("88133", "88200")
    assert _sync_same_post_daily(monkeypatch, [other] * 3, [date(2026, 11, 20)] * 3) == 2


def test_merged_post_with_new_date_still_adds_version(monkeypatch):
    a, b = (FSC_P1.replace("88133", n) for n in ("88200", "88300"))
    assert _sync_same_post_daily(monkeypatch, [a, b], [date(2026, 11, 20), date(2026, 11, 25)]) == 3
