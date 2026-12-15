"""기출 보호 — 시험에 나온 가이드라인이 정리 과정에서 사라지지 않게 한다.

배경: 2026-04 에 기출 고빈도 가이드라인 11건을 수동 시드했지만, 이후
DB 정리(병합·삭제) 과정을 거치며 대부분이 사라졌다. 이 항목들은 크롤러가
자동으로 다시 수집하지 못하는 문서라 한 번 지워지면 복구되지 않는다.

규칙: Guideline.exam_refs 에 값이 있으면 "보호" 항목이다.
- 수집 제외(exclude)는 force 없이는 거부한다.
- 병합·삭제 스크립트는 보호 항목을 지우는 쪽(merge source)으로 쓰지 않는다.
  병합이 필요하면 보호 항목을 남기는 쪽(canonical)으로 삼고, 지워지는 쪽의
  exam_refs 는 merge_exam_refs 로 합친다.
"""

from __future__ import annotations

import re
from typing import Protocol


class _HasExamRefs(Protocol):
    exam_refs: str | None


_SPLIT = re.compile(r"\s*[,;/\n]\s*")


def split_exam_refs(value: str | None) -> list[str]:
    """'137회 관리, 134회 응용' → ['137회 관리', '134회 응용'] (공백 정리, 빈 값 제거)."""
    if not value:
        return []
    out: list[str] = []
    for part in _SPLIT.split(value):
        part = re.sub(r"\s+", " ", part).strip()
        if part and part not in out:
            out.append(part)
    return out


def merge_exam_refs(*values: str | None) -> str | None:
    """여러 출제 이력을 순서를 유지하며 중복 없이 합친다. 모두 비면 None."""
    merged: list[str] = []
    for v in values:
        for part in split_exam_refs(v):
            if part not in merged:
                merged.append(part)
    return ", ".join(merged) or None


def is_protected(guideline: _HasExamRefs) -> bool:
    """출제 이력이 있는 항목인가."""
    return bool(split_exam_refs(getattr(guideline, "exam_refs", None)))


def pick_canonical(a: _HasExamRefs, b: _HasExamRefs) -> tuple[_HasExamRefs, _HasExamRefs]:
    """병합 시 (남길 쪽, 지울 쪽)을 고른다. 보호 항목은 항상 남긴다.

    둘 다 보호 항목이거나 둘 다 아니면 호출자가 준 순서(a 를 남김)를 따른다.
    """
    if is_protected(b) and not is_protected(a):
        return b, a
    return a, b
