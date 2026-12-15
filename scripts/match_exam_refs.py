"""
기출·모의 문항 ↔ 가이드라인 매칭 리포트 (DB 에 쓰지 않음).

옵시디언 볼트의 기출(0_기출/*/NNN 관리|응용.md)·KPC 모의(1_모의, 합숙/1_모의고사/*/*KPC NNN.md)
문항에서 가이드라인 이름을 뽑아 트래커의 가이드라인 제목과 맞춰 본다.

결과
- 커버리지: 문항이 근거로 든 가이드라인 문구 중 트래커에서 찾은 비율 (재현율 성격)
- 미매칭 목록: 트래커가 아직 갖고 있지 않은 출제 가이드라인 (수집 소스 보강 후보)
- exam_refs 후보: 가이드라인별 출제 이력 문자열 (사람이 검토 후 시드/DB 에 반영)

매칭 규칙 (단순·설명 가능하게 유지)
1. 문항에서 후보 문구 추출: [[링크]] 중 가이드 계열 단어가 든 것, 없으면 본문에서
   '… 가이드라인|안내서|지침|매뉴얼|가이드|해설서|참조모델|가이드북' 로 끝나는 구간.
2. 양쪽을 정규화: [현재 안내서] 같은 머리말, 괄호, 연도·버전, 공백·기호 제거.
3. 한쪽이 다른 쪽을 포함(정규화 8자 이상)하거나, 핵심 토큰 겹침(Jaccard) ≥ 0.75 이면 매칭.
   ('보안 가이드라인'처럼 짧은 문구는 버린다 — 정규화 8자 미만 문구는 매칭하지 않음)
   가이드라인/안내서 같은 유형어는 토큰에서 뺀다 — 유형어만 같아서 매칭되지 않게.

사용법:
    python scripts/match_exam_refs.py \
        --vault "~/obsidian/turtlesoup0/1_Project/정보 관리 기술사/999_기술사 준비" \
        --api http://localhost:8001 \
        [--manifest ../itpe-shared-manifests/guideline-manifest.json]  # API 대신 매니페스트
        [--since 130] [--out report.md]
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field

DOC_WORDS = r"가이드라인|가이드북|안내서|지침|매뉴얼|해설서|참조모델|가이드"
_DOC_RE = re.compile(DOC_WORDS)
_LINK_RE = re.compile(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]")
_PHRASE_RE = re.compile(
    r"([0-9A-Za-z가-힣·ㆍ\-\s]{2,60}?(?:" + DOC_WORDS + r"))"
)
_HEAD_RE = re.compile(r"^\s*\[[^\]]*\]\s*")  # [현재 안내서] 등
_PAREN_RE = re.compile(r"[\(\[（][^\)\]）]*[\)\]）]")
_YEAR_VER_RE = re.compile(
    r"(?:20\d{2}|'\d{2})\s*(?:년|년도|년판|판)?|v\s?\d+(?:\.\d+)*|ver\.?\s?\d+(?:\.\d+)*",
    re.I,
)
MIN_LEN = 8      # 정규화 후 최소 길이
JACCARD = 0.75   # 토큰 겹침 기준
_STOP = {
    "가이드라인", "가이드북", "안내서", "지침", "매뉴얼", "해설서", "가이드", "참조모델",
    "개정", "개정판", "배포", "안내", "발간", "공지", "및", "위한", "관한", "대한", "등",
}


@dataclass
class Question:
    ref: str            # "137회 관리" | "KPC 모의 129회"
    pos: str            # "2-4" (교시-번호)
    text: str
    phrases: list[str] = field(default_factory=list)


def norm(s: str) -> str:
    s = _HEAD_RE.sub("", s)
    s = _PAREN_RE.sub(" ", s)
    s = _YEAR_VER_RE.sub(" ", s)
    return re.sub(r"[^0-9A-Za-z가-힣]", "", s).lower()


def tokens(s: str) -> set[str]:
    s = _HEAD_RE.sub("", s)
    s = _PAREN_RE.sub(" ", s)
    s = _YEAR_VER_RE.sub(" ", s)
    toks = re.findall(r"[0-9A-Za-z]{2,}|[가-힣]{2,}", s.lower())
    out: set[str] = set()
    for t in toks:
        for w in _STOP:  # 붙어 쓴 유형어 제거 (예: '품질관리가이드라인' → '품질관리')
            if t.endswith(w) and len(t) > len(w) + 1:
                t = t[: -len(w)]
                break
        if t not in _STOP:
            out.add(t)
    return out


def extract_phrases(text: str) -> list[str]:
    links = [m.strip() for m in _LINK_RE.findall(text) if _DOC_RE.search(m)]
    if links:
        return links
    plain = _LINK_RE.sub(lambda m: m.group(1), text)
    out = []
    for m in _PHRASE_RE.findall(plain):
        p = re.sub(r"\s+", " ", m).strip(" -·")
        if len(norm(p)) >= MIN_LEN and p not in out:
            out.append(p)
    return out[:3]


def is_match(phrase: str, title: str) -> bool:
    a, b = norm(phrase), norm(title)
    if len(a) < MIN_LEN:
        return False
    if len(b) >= MIN_LEN and (a in b or b in a):
        return True
    ta, tb = tokens(phrase), tokens(title)
    if len(ta) < 2 or len(tb) < 2:
        return False
    return len(ta & tb) / len(ta | tb) >= JACCARD


# ── 입력 ────────────────────────────────────────────────


def parse_exam_md(path: str) -> dict[int, list[tuple[int, str]]]:
    """'# 1교시' 헤더 아래 '1. …' 또는 '- …' 목록을 문항으로 읽는다."""
    text = open(path, encoding="utf-8").read()
    cur = None
    out: dict[int, list[list]] = {}
    for line in text.split("\n"):
        m = re.match(r"^#+\s*([1-4])\s*교시", line)
        if m:
            cur = int(m.group(1))
            out.setdefault(cur, [])
            continue
        if not cur:
            continue
        m = re.match(r"^[ \xa0]{0,3}(\d+)\.\s*(.*)", line)
        if m:
            out[cur].append([int(m.group(1)), m.group(2)])
            continue
        m = re.match(r"^- (.*)", line)
        if m:
            out[cur].append([None, m.group(1)])
    for k, v in out.items():
        if any(n is None for n, _ in v):
            out[k] = [[i + 1, s] for i, (_, s) in enumerate(v)]
    return {k: [(n, s) for n, s in v] for k, v in out.items()}


def load_questions(vault: str, since: int = 0) -> list[Question]:
    vault = os.path.expanduser(vault)
    qs: list[Question] = []
    for f in sorted(glob.glob(os.path.join(vault, "0_기출", "*", "*.md"))):
        m = re.match(r"(\d{3}) (관리|응용)", os.path.basename(f))
        if not m or int(m.group(1)) < since:
            continue
        ref = f"{m.group(1)}회 {m.group(2)}"
        for g, items in parse_exam_md(f).items():
            qs += [Question(ref, f"{g}-{n}", t) for n, t in items]
    for f in sorted(glob.glob(os.path.join(vault, "1_모의, 합숙", "1_모의고사", "*", "*.md"))):
        m = re.search(r"KPC (\d+)", os.path.basename(f))
        if not m:
            continue
        ref = f"KPC 모의 {m.group(1)}회"
        for g, items in parse_exam_md(f).items():
            qs += [Question(ref, f"{g}-{n}", t) for n, t in items]
    for q in qs:
        q.phrases = extract_phrases(q.text)
    return qs


def load_guidelines(api: str | None, manifest: str | None) -> list[dict]:
    if manifest:
        data = json.load(open(os.path.expanduser(manifest), encoding="utf-8"))
        return [{"id": g["id"], "title": g["title"]} for g in data["guidelines"]]
    import httpx  # 프로젝트 의존성

    rows = httpx.get(f"{api.rstrip('/')}/guidelines", timeout=60).json()
    return [{"id": g["id"], "title": g["title"]} for g in rows]


# ── 리포트 ──────────────────────────────────────────────


def build_report(questions: list[Question], guidelines: list[dict]) -> dict:
    hits: dict[int, list[str]] = defaultdict(list)
    matched, unmatched = [], []
    for q in questions:
        for p in q.phrases:
            ids = [g["id"] for g in guidelines if is_match(p, g["title"])]
            (matched if ids else unmatched).append((q.ref, q.pos, p, ids))
            for gid in ids:
                if q.ref not in hits[gid]:
                    hits[gid].append(q.ref)
    total = len(matched) + len(unmatched)
    return {
        "phrases": total,
        "matched": len(matched),
        "coverage": round(len(matched) / total, 3) if total else None,
        "unmatched": unmatched,
        "matched_rows": matched,
        "exam_refs_candidates": {gid: ", ".join(refs) for gid, refs in hits.items()},
    }


def render_markdown(rep: dict, titles: dict[int, str]) -> str:
    lines = [
        "# 기출·모의 ↔ 가이드라인 매칭 리포트",
        "",
        f"- 문항에서 뽑은 가이드라인 문구: {rep['phrases']}",
        f"- 트래커에서 찾음: {rep['matched']} (커버리지 {rep['coverage']})",
        "",
        "## 미매칭 (수집 보강 후보)",
        "",
    ]
    lines += [f"- {r} {p}: {ph}" for r, p, ph, _ in rep["unmatched"]]
    lines += ["", "## exam_refs 후보 (검토 후 반영)", ""]
    for gid, refs in sorted(rep["exam_refs_candidates"].items()):
        lines.append(f"- #{gid} {titles.get(gid, '')[:60]} ← {refs}")
    lines += ["", "## 매칭 상세", ""]
    lines += [f"- {r} {p}: {ph} → {ids}" for r, p, ph, ids in rep["matched_rows"]]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True)
    ap.add_argument("--api", default="http://localhost:8001")
    ap.add_argument("--manifest")
    ap.add_argument("--since", type=int, default=0, help="이 회차 이상 기출만 (모의는 전부)")
    ap.add_argument("--out")
    args = ap.parse_args(argv)

    questions = load_questions(args.vault, args.since)
    guidelines = load_guidelines(args.api, args.manifest)
    rep = build_report(questions, guidelines)
    md = render_markdown(rep, {g["id"]: g["title"] for g in guidelines})
    if args.out:
        open(args.out, "w", encoding="utf-8").write(md)
    else:
        sys.stdout.write(md)
    print(
        f"[summary] 문항 {len(questions)}, 문구 {rep['phrases']}, 매칭 {rep['matched']}, "
        f"커버리지 {rep['coverage']}, exam_refs 후보 {len(rep['exam_refs_candidates'])}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
