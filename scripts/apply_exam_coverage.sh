#!/usr/bin/env bash
# 기출 보강(fix/exam-coverage) 일괄 적용 — Mac 호스트에서 실행.
#
# 순서가 중요하다: API 는 main 작업 트리에서 `uvicorn --reload` 로 돈다.
# 새 코드는 guidelines.exam_refs / exam_relevance 컬럼을 SELECT 하므로, main 에
# 병합(=핫 리로드)하기 *전에* 이 스크립트로 스키마를 올려 둬야 한다.
# 새 컬럼은 nullable 추가라 구 코드는 영향이 없다.
#
# 권장 실행 위치: fix/exam-coverage 브랜치의 별도 worktree
#   git -C ~/Projects/itpe-guideline-tracker-api worktree add \
#       ~/Projects/gt-exam-coverage fix/exam-coverage
#   cd ~/Projects/gt-exam-coverage && bash scripts/apply_exam_coverage.sh
# (main 에 이미 병합했다면 저장소 루트에서 그대로 실행해도 된다)
#
# 단계 (모두 재실행 안전):
#   1) pg_dump 백업 → $REPO_ROOT/backups/guideline_tracker_<시각>.dump
#   2) alembic upgrade head
#   3) 크롤 소스 동기화(sync_crawl_configs) + 기출 시드(seed_exam_guidelines)
#   4) 활성 잡음 규칙을 기존 행에 적용(apply_noise_rules)
#   5) exam_relevance 재계산(recompute_relevance)
#   6) 확인(verify_exam_coverage)
#
# 환경: REPO_ROOT(기본 ~/Projects/itpe-guideline-tracker-api) 의 .venv 와 .env 를 쓴다.
#       DATABASE_URL 은 .env 에서 읽어 환경변수로만 넘기고 출력하지 않는다.

set -euo pipefail

REPO_ROOT="${REPO_ROOT:-$HOME/Projects/itpe-guideline-tracker-api}"
CODE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="$REPO_ROOT/backups"

step() { printf '\n== %s ==\n' "$*"; }

[[ -f "$REPO_ROOT/.env" ]] || { echo "없음: $REPO_ROOT/.env" >&2; exit 1; }
[[ -x "$REPO_ROOT/.venv/bin/python" ]] || { echo "없음: $REPO_ROOT/.venv" >&2; exit 1; }
# shellcheck disable=SC1091
source "$REPO_ROOT/.venv/bin/activate"
cd "$CODE_DIR"
echo "코드: $CODE_DIR ($(git rev-parse --abbrev-ref HEAD) @ $(git rev-parse --short HEAD))"
echo "환경: $REPO_ROOT/.env, $REPO_ROOT/.venv"

# .env 의 DATABASE_URL 을 비밀번호 출력 없이 export (앱은 환경변수를 .env 보다 우선한다)
DATABASE_URL="$(python - "$REPO_ROOT/.env" <<'PY'
import sys
from dotenv import dotenv_values
url = dotenv_values(sys.argv[1]).get("DATABASE_URL") or ""
if not url:
    sys.exit("DATABASE_URL 이 .env 에 없습니다")
print(url)
PY
)"
export DATABASE_URL

step "1) 백업 (pg_dump)"
command -v pg_dump >/dev/null || { echo "pg_dump 가 PATH 에 없습니다 (brew 의 postgresql bin 확인)" >&2; exit 1; }
# libpq 표준 환경변수로 넘겨 비밀번호가 명령행·로그에 드러나지 않게 한다
eval "$(python - <<'PY'
import os, shlex
from urllib.parse import unquote, urlsplit
u = urlsplit(os.environ["DATABASE_URL"].replace("+asyncpg", ""))
env = {
    "PGHOST": u.hostname or "localhost",
    "PGPORT": str(u.port or 5432),
    "PGUSER": unquote(u.username or ""),
    "PGPASSWORD": unquote(u.password or ""),
    "PGDATABASE": u.path.lstrip("/"),
}
for k, v in env.items():
    print(f"export {k}={shlex.quote(v)}")
PY
)"
mkdir -p "$BACKUP_DIR"
BACKUP_FILE="$BACKUP_DIR/$(basename "$PGDATABASE")_$(date +%Y%m%d_%H%M%S).dump"
pg_dump -Fc -f "$BACKUP_FILE"
echo "백업: $BACKUP_FILE ($(du -h "$BACKUP_FILE" | cut -f1))"

step "2) alembic upgrade head"
echo "현재: $(alembic current 2>/dev/null | tail -1)"
alembic upgrade head
echo "이후: $(alembic current 2>/dev/null | tail -1)"

step "3) 크롤 소스 동기화 + 기출 시드"
python scripts/sync_crawl_configs.py
python scripts/seed_exam_guidelines.py

step "4) 활성 잡음 규칙 적용"
python scripts/apply_noise_rules.py

step "5) exam_relevance 재계산"
python scripts/recompute_relevance.py

step "6) 확인"
python scripts/verify_exam_coverage.py

echo
echo "완료. 되돌리기: bash scripts/rollback_exam_coverage.sh (백업: $BACKUP_FILE)"
