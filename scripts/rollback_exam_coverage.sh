#!/usr/bin/env bash
# apply_exam_coverage.sh 되돌리기 — Mac 호스트에서 실행.
#
#   bash scripts/rollback_exam_coverage.sh              # 1단계만: 규칙 제외 복구
#   bash scripts/rollback_exam_coverage.sh --downgrade  # + 스키마 내리기
#
# 순서:
#   1) 활성 잡음 규칙으로 제외한 행 복구 (exclusion_note 'noise_rule:%' 인 행만)
#   2) (--downgrade) alembic downgrade d1e8b3c62a47
#      → guidelines.exam_relevance, exam_refs 컬럼 삭제. 기출 시드로 만든 행은
#        남지만 출제 이력 값은 사라진다.
#      ⚠ main 에 fix/exam-coverage 가 병합된 상태에서 내리면, 핫 리로드된 API 가
#        없는 컬럼을 SELECT 하다 500 이 난다. 그래서 REPO_ROOT 의 main 에 새
#        마이그레이션 파일이 있으면 멈춘다 — 먼저 병합을 되돌릴 것:
#          git -C "$REPO_ROOT" revert -m 1 <병합 커밋>
#   3) 완전 복원이 필요하면 백업에서 (자동 실행하지 않음 — 안내만 출력)
#
# 이 스크립트는 fix/exam-coverage 코드(worktree 또는 병합된 저장소)에서 실행한다:
# 1단계에 새 코드가, 2단계에 새 마이그레이션 파일이 필요하다.

set -euo pipefail

REPO_ROOT="${REPO_ROOT:-$HOME/Projects/itpe-guideline-tracker-api}"
CODE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PREV_REVISION="d1e8b3c62a47"
DOWNGRADE=0
[[ "${1:-}" == "--downgrade" ]] && DOWNGRADE=1

step() { printf '\n== %s ==\n' "$*"; }

# shellcheck disable=SC1091
source "$REPO_ROOT/.venv/bin/activate"
cd "$CODE_DIR"
DATABASE_URL="$(python -c 'import sys; from dotenv import dotenv_values; print(dotenv_values(sys.argv[1]).get("DATABASE_URL") or "")' "$REPO_ROOT/.env")"
[[ -n "$DATABASE_URL" ]] || { echo "DATABASE_URL 이 .env 에 없습니다" >&2; exit 1; }
export DATABASE_URL

step "1) 규칙 제외 복구 (apply_noise_rules --rollback)"
echo "exclusion_note 가 'noise_rule:' 로 시작하는 행의 excluded_at·사유를 지우고 규칙 판정 기록을 삭제합니다."
python scripts/apply_noise_rules.py --rollback

if [[ $DOWNGRADE -eq 1 ]]; then
    step "2) alembic downgrade $PREV_REVISION"
    # API 는 REPO_ROOT 작업 트리의 코드로 돈다. 그 코드에 새 마이그레이션이 있으면
    # (= 병합된 상태) 새 컬럼을 읽으므로 내리면 안 된다.
    if [[ -f "$REPO_ROOT/alembic/versions/b9e4d7a1c3f6_add_guideline_exam_relevance.py" \
          && -z "${FORCE_DOWNGRADE:-}" ]]; then
        echo "중단: $REPO_ROOT 작업 트리에 fix/exam-coverage 가 병합돼 있습니다." >&2
        echo "       API 가 새 컬럼을 읽으므로 먼저 병합을 되돌린 뒤(git revert -m 1 <병합 커밋>)" >&2
        echo "       fix/exam-coverage worktree 에서 다시 실행하세요. (API 를 멈췄다면 FORCE_DOWNGRADE=1)" >&2
        exit 1
    fi
    echo "guidelines.exam_relevance, guidelines.exam_refs 컬럼을 삭제합니다."
    alembic downgrade "$PREV_REVISION"
    echo "이후: $(alembic current 2>/dev/null | tail -1)"
else
    echo
    echo "(스키마는 그대로 둠 — 내리려면 --downgrade)"
fi

step "3) 백업에서 완전 복원 (수동)"
LATEST="$(ls -t "$REPO_ROOT"/backups/*.dump 2>/dev/null | head -1 || true)"
echo "가장 최근 백업: ${LATEST:-없음}"
echo "API·Celery 를 멈춘 뒤:"
echo "  pg_restore --clean --if-exists --no-owner -d <DB 이름> \"${LATEST:-<백업 파일>}\""
echo "(연결 정보는 .env 의 DATABASE_URL 과 같게. 이 스크립트는 복원을 실행하지 않습니다)"
