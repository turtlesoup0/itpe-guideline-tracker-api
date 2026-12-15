"""기출 보호 + 시드 멱등성 테스트 (DB 불필요).

배경: 2026-04 수동 시드한 기출 고빈도 가이드라인 11건 중 10건이 이후 DB에서
사라졌다. 시드는 몇 번을 돌려도 중복을 만들지 않아야 하고, 출제 이력이 있는
항목은 실수로 수집 제외되지 않아야 한다.
"""

import asyncio
import importlib.util
from datetime import date
from pathlib import Path

import pytest

from app.models.guideline import ExclusionCategory, Guideline
from app.services.exclusion import ExclusionError, exclude_guideline
from app.services.protection import (
    is_protected,
    merge_exam_refs,
    pick_canonical,
    split_exam_refs,
)

_SEED = Path(__file__).resolve().parent.parent / "scripts" / "seed_exam_guidelines.py"
_spec = importlib.util.spec_from_file_location("seed_exam_guidelines", _SEED)
seed = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(seed)


def _item(**kw):
    base = {
        "agency_code": "NIA",
        "title": "지능정보기술 감리 실무 가이드",
        "category": "ai",
        "description": "-",
        "source_url": "https://www.nia.or.kr/site/nia_kor/ex/bbs/List.do?cbIdx=99860",
        "published_date": date(2023, 2, 1),
        "exam_refs": "130회 관리, 134회 응용",
    }
    base.update(kw)
    return base


def test_merge_exam_refs_dedupes_and_keeps_order():
    assert merge_exam_refs("137회 관리,  134회 응용", "134회 응용, 모의 129회") == (
        "137회 관리, 134회 응용, 모의 129회"
    )
    assert merge_exam_refs(None, "") is None
    assert split_exam_refs(" a ;b\nb ") == ["a", "b"]


def test_plan_creates_when_absent():
    [a] = seed.plan_seed([_item()], [])
    assert a.kind == "create"
    assert a.new_exam_refs == "130회 관리, 134회 응용"


def test_plan_is_idempotent_on_rerun():
    existing = [seed.ExistingRow(1, "NIA", "지능정보기술 감리 실무 가이드", None,
                                 "130회 관리, 134회 응용")]
    [a] = seed.plan_seed([_item()], existing)
    assert a.kind == "noop" and a.existing_id == 1


def test_plan_matches_versioned_title_and_merges_refs():
    # 크롤러가 먼저 "(2023.2.)" 붙은 제목으로 수집해 둔 경우 — 새로 만들지 않고 이력만 합친다
    existing = [seed.ExistingRow(7, "NIA", "지능정보기술 감리 실무 가이드(2023.2.)", None, None)]
    [a] = seed.plan_seed([_item()], existing)
    assert a.kind == "update_refs" and a.existing_id == 7
    assert a.new_exam_refs == "130회 관리, 134회 응용"


def test_plan_matches_same_url_across_agencies_and_warns_if_excluded():
    url = "https://www.sw.or.kr/site/sw/ex/board/View.do?cbIdx=276&bcIdx=63607"
    existing = [seed.ExistingRow(9, "SPRI", "SW 대가 가이드", url, None, excluded=True)]
    item = _item(agency_code="MSIT", title="SW사업 대가산정 가이드", source_url=url)
    [a] = seed.plan_seed([item], existing)
    assert a.kind == "update_refs" and a.existing_id == 9
    assert a.warning


def test_plan_does_not_match_other_document_of_same_agency():
    other = "SW사업자를 위한 정보시스템 감리준비 및 대응 가이드"
    existing = [seed.ExistingRow(3, "NIA", other, None, None)]
    [a] = seed.plan_seed([_item(source_url=None)], existing)
    assert a.kind == "create"


def test_seed_items_use_agency_codes():
    for item in seed.EXAM_GUIDELINES:
        assert "agency_id" not in item
        assert item["agency_code"] in {
            "PIPC", "MSIT", "KISA", "NIS", "FSC", "NIA", "MOIS", "SPRI", "KCC", "FSI", "TTA",
        }


def test_protected_guideline_requires_force_to_exclude():
    g = Guideline(title="AI 학습용 데이터 품질관리 가이드라인", exam_refs="139회 관리")
    assert is_protected(g)
    with pytest.raises(ExclusionError):
        # 보호 검사는 DB 접근 전에 일어나야 한다 (db=None 이어도 거부)
        asyncio.run(exclude_guideline(None, g, ExclusionCategory.NON_IT, "x"))
    assert g.excluded_at is None


def test_pick_canonical_keeps_protected_row():
    plain = Guideline(title="a")
    prot = Guideline(title="b", exam_refs="140회 관리")
    keep, drop = pick_canonical(plain, prot)
    assert keep is prot and drop is plain
