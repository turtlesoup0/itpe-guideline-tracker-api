"""
9개 추적 대상 기관의 크롤링 설정 레지스트리.

DB 시드 데이터로 사용됩니다. 각 기관별 게시판 URL, CSS 셀렉터,
크롤링 주기, 키워드 필터를 정의합니다.
"""

from dataclasses import dataclass, field


@dataclass
class CrawlTarget:
    """크롤링 대상 페이지 설정."""

    label: str
    source_type: str                       # "rss" | "bbs_list" | "law_api"
    url: str
    schedule: str = "weekly"               # daily | weekly | monthly | quarterly
    list_selector: str | None = None       # 게시판 행(row) CSS 셀렉터
    title_selector: str | None = None
    date_selector: str | None = None
    link_selector: str | None = None
    pagination_param: str | None = None
    max_pages: int = 3
    keyword_filter: list[str] = field(default_factory=list)
    # 이 게시판에서 수집되는 항목의 유형: 보도자료/공지사항 게시판이면 "announcement",
    # 자료실/가이드/매뉴얼 게시판이면 "guideline" (기본값)
    item_type: str = "guideline"
    # 소스가 폐쇄/이관된 경우 False — seed 시 비활성 상태로 등록되어 크롤 대상에서 제외
    is_active: bool = True


@dataclass
class AgencySeed:
    """기관 시드 데이터."""

    code: str
    name: str
    short_name: str
    homepage_url: str
    description: str
    targets: list[CrawlTarget]


# ── 키워드 필터 공통 ─────────────────────────────────────

GUIDELINE_KEYWORDS = [
    "가이드라인", "가이드", "지침", "안내서", "매뉴얼", "기준",
    "해설서", "안내", "표준", "핸드북", "가이드북", "점검표",
    "보고서", "백서", "사례집",
]

# 보도·발표 게시판 필터 — 가이드라인/법령/고시 발표성 글만 수집
# (단순 홍보성 보도자료, 행사 안내, 인사 소식 등은 제외)
ANNOUNCEMENT_KEYWORDS = GUIDELINE_KEYWORDS + [
    # 법령·행정규칙 유형
    "고시", "시행령", "시행규칙", "훈령", "예규", "규정",
    # 변경 키워드 (제정/개정/폐지)
    "개정", "제정", "폐지",
    # 정책 방안·대책
    "방안", "대책",
]


# ── 9개 기관 시드 데이터 ─────────────────────────────────

AGENCY_SEEDS: list[AgencySeed] = [
    # ─────────────────────────────────────────────────────
    # 1. 개인정보보호위원회 (PIPC)
    # ─────────────────────────────────────────────────────
    AgencySeed(
        code="PIPC",
        name="개인정보보호위원회",
        short_name="개인정보위",
        homepage_url="https://www.pipc.go.kr",
        description="개인정보 보호 정책 수립, 고시·가이드라인 발행",
        targets=[
            CrawlTarget(
                label="법령정보 (고시·훈령)",
                source_type="bbs_list",
                url="https://www.pipc.go.kr/np/cop/bbs/selectBoardList.do?bbsId=BS217&mCode=D010030000",
                schedule="weekly",
                pagination_param="pageIndex",
                max_pages=8,  # 현행 안내서가 4페이지 이후에도 존재
                keyword_filter=GUIDELINE_KEYWORDS,
            ),
            CrawlTarget(
                label="보도자료",
                source_type="bbs_list",
                url="https://www.pipc.go.kr/np/cop/bbs/selectBoardList.do?bbsId=BS074&mCode=C020010000",
                schedule="daily",
                pagination_param="pageIndex",
                keyword_filter=ANNOUNCEMENT_KEYWORDS,
            item_type="announcement",
            ),
        ],
    ),
    # ─────────────────────────────────────────────────────
    # 2. 과학기술정보통신부 (MSIT)
    # ─────────────────────────────────────────────────────
    AgencySeed(
        code="MSIT",
        name="과학기술정보통신부",
        short_name="과기정통부",
        homepage_url="https://www.msit.go.kr",
        description="ICT 정책, 정보보호, SW산업 관련 고시·훈령 발행",
        targets=[
            # NOTE: msit.go.kr 게시판은 JS 동적 렌더링 → 정적 크롤링 불가.
            # 법제처 행정규칙 API (kordoc MCP search_admin_rule)로 대체 수집.
            CrawlTarget(
                label="훈령·예규·고시 (법제처 API)",
                source_type="law_api",
                url="https://www.law.go.kr",  # 법제처 API 사용
                schedule="weekly",
                keyword_filter=GUIDELINE_KEYWORDS,
            ),
            # AI 기본법(2026.01.22 시행) 가이드라인 5종 — KOSA 통합 페이지에서 수집
            # 투명성/안전성/고영향 판단/사업자 책무/영향평가
            # KOSA SW사업 대가 자료실 — 「SW사업 대가산정 가이드」(매년 개정, 기출·모의 6회)와
            # AI 사업 대가산정 참고자료 등. 테이블형 게시판(span.bbsSubjectText / span.bbsRowDate).
            CrawlTarget(
                label="SW사업 대가산정 자료실 (KOSA)",
                source_type="bbs_list",
                url="https://www.sw.or.kr/site/sw/ex/board/List.do?cbIdx=276",
                schedule="monthly",
                list_selector="table tbody tr",
                title_selector="span.bbsSubjectText",
                date_selector="span.bbsRowDate",
                link_selector="td.left a",
                pagination_param="pageIndex",
                max_pages=3,
                keyword_filter=GUIDELINE_KEYWORDS + ["대가"],
            ),
            CrawlTarget(
                label="AI 기본법 가이드라인 (KOSA 통합)",
                source_type="bbs_list",  # static_pubs 모듈로 라우팅 (URL 매칭)
                url="https://www.sw.or.kr/AI_act_helpdesk/main.jsp",
                schedule="weekly",
                keyword_filter=GUIDELINE_KEYWORDS,
            ),
        ],
    ),
    # ─────────────────────────────────────────────────────
    # 3. 한국인터넷진흥원 (KISA)
    # ─────────────────────────────────────────────────────
    AgencySeed(
        code="KISA",
        name="한국인터넷진흥원",
        short_name="KISA",
        homepage_url="https://www.kisa.or.kr",
        description="정보보호·개인정보 기술 가이드라인, 보안 안내서 발행",
        targets=[
            CrawlTarget(
                label="정보보호 안내서",
                source_type="bbs_list",
                url="https://www.kisa.or.kr/2060204",
                schedule="weekly",
                pagination_param="page",
                max_pages=5,
                keyword_filter=[],  # 자료실 자체가 가이드라인 전용
            ),
            CrawlTarget(
                label="정보보호 매뉴얼·사례집",
                source_type="bbs_list",
                url="https://www.kisa.or.kr/2060205",
                schedule="weekly",
                pagination_param="page",
                max_pages=5,
                keyword_filter=[],
            ),
            CrawlTarget(
                label="개인정보보호 가이드라인",
                source_type="bbs_list",
                url="https://www.kisa.or.kr/2060202",
                schedule="weekly",
                pagination_param="page",
                max_pages=5,
                keyword_filter=[],
            ),
            CrawlTarget(
                label="가이드라인 자료실 (통합)",
                source_type="bbs_list",
                url="https://www.kisa.or.kr/2060207",
                schedule="weekly",
                pagination_param="page",
                keyword_filter=[],
            ),
            # 공지사항 — 자료실에 안 올라가는 가이드가 여기로만 공지되는 경우가 있음.
            # (예: 'AI 보안 레드티밍 가이드'(2026.07)는 자료실 4곳에 없고 공지에만 존재)
            # 블록체인 행사·채용·공모 등 잡음이 많아 키워드 필터 필수.
            CrawlTarget(
                label="공지사항",
                source_type="bbs_list",
                url="https://www.kisa.or.kr/401",
                schedule="weekly",
                pagination_param="page",
                max_pages=5,
                keyword_filter=GUIDELINE_KEYWORDS,
            ),
        ],
    ),
    # ─────────────────────────────────────────────────────
    # 4. 국가정보원 / 국가사이버안보센터 (NIS)
    # ─────────────────────────────────────────────────────
    AgencySeed(
        code="NIS",
        name="국가사이버안보센터",
        short_name="NCSC",
        homepage_url="https://www.ncsc.go.kr",
        description="보안적합성 검증, 암호모듈 검증기준, 사이버보안 가이드",
        targets=[
            # NOTE(2026-08): NCSC 사이트 개편으로 아래 두 게시판은 404 (소스 소멸).
            #   ncsc.go.kr:4018/main/cop/bbs/... → 신 사이트(ncsc.go.kr, JS+토큰 URL)로 이관되며
            #   '지침'·'자료실' 게시판 자체가 공개 메뉴에서 사라짐(공지/교육자료/발간자료만 존재).
            #   신 사이트 발간자료는 nis.go.kr AF 소스와 내용이 중복되어 별도 추가하지 않음.
            #   이미 수집된 「국가 사이버보안 기본지침」 등 7건은 DB에 보존되나 갱신 추적 불가.
            #   → 재공개 시 Playwright table_group 프로필로 복구 가능 (playwright_bbs.py 참고).
            CrawlTarget(
                label="자료실",
                source_type="bbs_list",
                url="https://www.ncsc.go.kr:4018/main/cop/bbs/selectBoardList.do?bbsId=SecurityAdvice_main",
                schedule="monthly",
                keyword_filter=GUIDELINE_KEYWORDS,
                is_active=False,
            ),
            CrawlTarget(
                label="NCSC 지침",
                source_type="bbs_list",
                url="https://www.ncsc.go.kr:4018/main/cop/bbs/selectBoardList.do?bbsId=InstructionGuide_main",
                schedule="weekly",
                keyword_filter=GUIDELINE_KEYWORDS,
                is_active=False,
            ),
            # 국정원 보도자료 — 표준 BBS
            CrawlTarget(
                label="국정원 보도자료",
                source_type="bbs_list",
                url="https://www.nis.go.kr:4016/CM/1_4/list.do",
                schedule="weekly",
                list_selector="table tbody tr",
                title_selector="a.text-table-ellipsis",
                link_selector="a.text-table-ellipsis",
                pagination_param="currentPage",
                max_pages=3,
                keyword_filter=ANNOUNCEMENT_KEYWORDS,
            item_type="announcement",
            ),
            # 국정원 사이버·AI안보 발간자료 — static_pubs 모듈로 라우팅 (URL로 감지)
            CrawlTarget(
                label="사이버·AI안보 발간자료",
                source_type="bbs_list",  # dispatcher는 agency+url 매칭으로 static_pubs 라우팅
                url="https://www.nis.go.kr:4016/AF/1_7_7_1.do",
                schedule="monthly",
                keyword_filter=GUIDELINE_KEYWORDS,
            ),
        ],
    ),
    # ─────────────────────────────────────────────────────
    # 5. 금융위원회 (FSC)
    # ─────────────────────────────────────────────────────
    AgencySeed(
        code="FSC",
        name="금융위원회",
        short_name="금융위",
        homepage_url="https://www.fsc.go.kr",
        description="전자금융감독규정, 금융보안 가이드라인 발행",
        targets=[
            CrawlTarget(
                label="보도자료",
                source_type="bbs_list",
                url="https://www.fsc.go.kr/no010101",
                schedule="daily",
                list_selector=".board-list-wrap > ul > li",
                title_selector=".subject a",
                # ul/li 구조라 td 기반 날짜 탐색이 안 된다 → 명시 (없으면 크롤일로 저장됨)
                date_selector=".day",
                pagination_param="curPage",
                keyword_filter=ANNOUNCEMENT_KEYWORDS + ["전자금융", "금융보안", "핀테크"],
            item_type="announcement",
            ),
            CrawlTarget(
                label="고시·훈령",
                source_type="bbs_list",
                url="https://www.fsc.go.kr/po040200",
                schedule="weekly",
                list_selector=".board-list-wrap > ul > li",
                title_selector=".subject a",
                date_selector=".day",
                pagination_param="curPage",
                max_pages=5,
                keyword_filter=ANNOUNCEMENT_KEYWORDS,
                item_type="announcement",  # 개별 행정 고시 (정책 발표 성격)
            ),
            CrawlTarget(
                label="RSS 보도자료",
                source_type="rss",
                url="https://www.fsc.go.kr/about/fsc_bbs_rss/?fid=0111",
                schedule="daily",
                keyword_filter=ANNOUNCEMENT_KEYWORDS,
            item_type="announcement",
            ),
        ],
    ),
    # ─────────────────────────────────────────────────────
    # 6. 한국지능정보사회진흥원 (NIA)
    # ─────────────────────────────────────────────────────
    AgencySeed(
        code="NIA",
        name="한국지능정보사회진흥원",
        short_name="NIA",
        homepage_url="https://www.nia.or.kr",
        description="전자정부 표준프레임워크, 정보화 가이드, AI 윤리 가이드",
        targets=[
            CrawlTarget(
                label="발간물",
                source_type="bbs_list",
                url="https://www.nia.or.kr/site/nia_kor/ex/bbs/List.do?cbIdx=39485",
                schedule="monthly",
                list_selector=".board_type01 li",
                title_selector="a",       # a[title] 속성에 제목 포함
                date_selector="span.src",  # "2026.04.13조회수 235" → 날짜 파싱
                pagination_param="pageIndex",
                keyword_filter=[],  # 발간물 페이지 자체가 선별 콘텐츠
            ),
            CrawlTarget(
                label="공지사항",
                source_type="bbs_list",
                url="https://www.nia.or.kr/site/nia_kor/ex/bbs/List.do?cbIdx=99835",
                schedule="weekly",
                list_selector=".board_type01 li",
                title_selector="a",
                date_selector="span.src",
                pagination_param="pageIndex",
                max_pages=15,
                keyword_filter=GUIDELINE_KEYWORDS + ["배포", "발간"],
                # NIA 공지사항은 실제 가이드라인·발간물 안내가 많음 → guideline 유지
            ),
            # 정보시스템 감리자료실 — 지능정보기술 감리 실무 가이드, 감리 발주·수행가이드,
            # 운영·유지보수 감리 점검 가이드 등. 감리 가이드류는 기출·모의 7회 출제됐지만
            # 발간물/공지 게시판에는 올라오지 않아 그동안 수집되지 않았다.
            # (2026-12 확인: 목록 구조가 발간물 게시판과 같은 .board_type01 템플릿)
            CrawlTarget(
                label="정보시스템 감리자료실",
                source_type="bbs_list",
                url="https://www.nia.or.kr/site/nia_kor/ex/bbs/List.do?cbIdx=99860",
                schedule="monthly",
                list_selector=".board_type01 li",
                title_selector="a",
                date_selector="span.src",
                pagination_param="pageIndex",
                max_pages=5,
                # 대가 산정계산기(엑셀) 공지 등은 soft 태그(keyword_matched=False)로 남는다
                keyword_filter=GUIDELINE_KEYWORDS,
            ),
            # NIA 보도자료 (참고용 — 대부분 홍보성, 선별 수집)
            CrawlTarget(
                label="보도자료",
                source_type="bbs_list",
                url="https://www.nia.or.kr/site/nia_kor/ex/bbs/List.do?cbIdx=90549",
                schedule="weekly",
                list_selector=".board_type01 li",
                title_selector="a",
                date_selector="span.src",
                pagination_param="pageIndex",
                max_pages=3,
                keyword_filter=ANNOUNCEMENT_KEYWORDS,
                item_type="announcement",
            ),
        ],
    ),
    # ─────────────────────────────────────────────────────
    # 7. 행정안전부 (MOIS)
    # ─────────────────────────────────────────────────────
    AgencySeed(
        code="MOIS",
        name="행정안전부",
        short_name="행안부",
        homepage_url="https://www.mois.go.kr",
        description="정보시스템 구축·운영 지침, 클라우드 보안, 전자정부 가이드",
        targets=[
            CrawlTarget(
                label="보도자료",
                source_type="bbs_list",
                url="https://www.mois.go.kr/frt/bbs/type010/commonSelectBoardList.do?bbsId=BBSMSTR_000000000008",
                schedule="daily",
                pagination_param="pageIndex",
                keyword_filter=ANNOUNCEMENT_KEYWORDS + ["정보시스템", "클라우드", "전자정부"],
            item_type="announcement",
            ),
            CrawlTarget(
                label="정보화 표준·지침 자료실",
                source_type="bbs_list",
                url="https://www.mois.go.kr/frt/bbs/type001/commonSelectBoardList.do?bbsId=BBSMSTR_000000000045",
                schedule="weekly",
                pagination_param="pageIndex",
                max_pages=5,
                keyword_filter=[],  # 자료실 자체가 표준·지침 전용
            ),
            CrawlTarget(
                label="훈령·예규·고시",
                source_type="bbs_list",
                url="https://www.mois.go.kr/frt/bbs/type001/commonSelectBoardList.do?bbsId=BBSMSTR_000000000016",
                schedule="weekly",
                pagination_param="pageIndex",
                max_pages=5,
                keyword_filter=GUIDELINE_KEYWORDS + ["정보시스템", "클라우드", "전자정부", "보안"],
            ),
            CrawlTarget(
                label="RSS 피드",
                source_type="rss",
                url="https://www.mois.go.kr/gpms/view/jsp/rss/rss.jsp?ctxCd=1012",
                schedule="daily",
                keyword_filter=ANNOUNCEMENT_KEYWORDS,
            item_type="announcement",
            ),
        ],
    ),
    # ─────────────────────────────────────────────────────
    # 8. 소프트웨어정책연구소 (SPRi)
    # ─────────────────────────────────────────────────────
    AgencySeed(
        code="SPRI",
        name="소프트웨어정책연구소",
        short_name="SPRi",
        homepage_url="https://www.spri.kr",
        description="SW대가기준, SW산업 동향, 정책 연구 보고서",
        targets=[
            CrawlTarget(
                label="발간물",
                source_type="bbs_list",
                url="https://www.spri.kr/posts?code=data_all",
                schedule="monthly",
                list_selector=".com_list_box > ul > li",
                title_selector=".title a",
                date_selector=".data_list_area .list li:first-child .text",
                pagination_param="data_page",
                keyword_filter=[],  # 발간물 페이지 자체가 선별 콘텐츠
            ),
        ],
    ),
    # ─────────────────────────────────────────────────────
    # 11. 한국정보통신기술협회 (TTA)
    # ─────────────────────────────────────────────────────
    # TTA 신 사이트는 Next.js SPA — Playwright headless로 렌더링 후 수집.
    # 셀렉터/wait는 app/crawlers/playwright_bbs.py PROFILES에서 관리.
    AgencySeed(
        code="TTA",
        name="한국정보통신기술협회",
        short_name="TTA",
        homepage_url="https://www.tta.or.kr",
        description="ICT 표준 제정, AI 표준 평가, 표준화 가이드라인 발행. AI 기본법 지원기관.",
        targets=[
            CrawlTarget(
                label="보도자료",
                source_type="bbs_list",  # dispatcher가 agency+url로 Playwright 라우팅
                url="https://www.tta.or.kr/tta/selectBbsNttList?bbsNo=22&key=11",
                schedule="weekly",
                keyword_filter=ANNOUNCEMENT_KEYWORDS,
                item_type="announcement",
            ),
            CrawlTarget(
                label="공지사항",
                source_type="bbs_list",
                url="https://www.tta.or.kr/tta/selectBbsNttList?bbsNo=20&key=10",
                schedule="weekly",
                keyword_filter=ANNOUNCEMENT_KEYWORDS,
                item_type="announcement",
            ),
            CrawlTarget(
                label="TTA 간행물 (Journal)",
                source_type="bbs_list",
                url="https://www.tta.or.kr/tta/selectBbsNttList?bbsNo=24&key=12",
                schedule="monthly",
                keyword_filter=GUIDELINE_KEYWORDS,
            ),
        ],
    ),
    # ─────────────────────────────────────────────────────
    # 10. 금융보안원 (FSI)
    # ─────────────────────────────────────────────────────
    AgencySeed(
        code="FSI",
        name="금융보안원",
        short_name="금융보안원",
        homepage_url="https://www.fsec.or.kr",
        description="금융분야 IT 보안 가이드·해설서 발행 (금융위 산하)",
        targets=[
            # FSI 자료마당 list 페이지는 JS 렌더링이라 BbsCrawler 불가.
            # detail 페이지는 SSR이므로 bbsNo 증분 스캔 방식 사용 (crawlers/fsi.py).
            # agency_code=="FSI" 분기에서 자동 처리됨.
            CrawlTarget(
                label="자료마당 가이드 (bbsNo 증분 스캔)",
                source_type="bbs_list",  # dispatcher는 agency_code로 라우팅
                url="https://www.fsec.or.kr/bbs/list?menuNo=222",
                schedule="weekly",
                keyword_filter=GUIDELINE_KEYWORDS,
            ),
            # 금융보안원 보도자료 (menuNo=69) — detail SSR 이용한 bbsNo 증분 스캔
            CrawlTarget(
                label="보도자료 (bbsNo 증분 스캔)",
                source_type="bbs_list",
                url="https://www.fsec.or.kr/bbs/list?menuNo=69",
                schedule="weekly",
                keyword_filter=ANNOUNCEMENT_KEYWORDS,
                item_type="announcement",
            ),
        ],
    ),
    # ─────────────────────────────────────────────────────
    # 9. 방송통신위원회 (KCC)
    # ─────────────────────────────────────────────────────
    AgencySeed(
        code="KCC",
        name="방송통신위원회",
        short_name="방통위",
        homepage_url="https://www.kmcc.go.kr",
        description="이용자보호 기준, 스팸방지 가이드, 통신 관련 고시",
        targets=[
            # NOTE: kcc.go.kr → kmcc.go.kr 리다이렉트 + JS 동적 렌더링 → BBS 크롤링 불가.
            # 법제처 행정규칙 DRF API로 대체 수집.
            CrawlTarget(
                label="고시·훈령 (법제처 API)",
                source_type="law_api",
                url="https://www.law.go.kr",
                schedule="weekly",
                keyword_filter=GUIDELINE_KEYWORDS,
            ),
            # 방통위 보도자료 — kcc.go.kr (SSR 게시판)
            CrawlTarget(
                label="보도자료",
                source_type="bbs_list",
                url="https://kcc.go.kr/user.do?boardId=1113&page=A05030000",
                schedule="weekly",
                list_selector="tbody tr",
                title_selector="a[href*='boardSeq']",
                link_selector="a[href*='boardSeq']",
                pagination_param="cp",
                max_pages=3,
                keyword_filter=ANNOUNCEMENT_KEYWORDS,
                item_type="announcement",
            ),
        ],
    ),
]


def get_agency_seed(code: str) -> AgencySeed | None:
    """기관 코드로 시드 데이터 조회."""
    return next((a for a in AGENCY_SEEDS if a.code == code), None)
