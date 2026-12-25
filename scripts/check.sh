#!/usr/bin/env bash
# 유일한 수용 명령(docs/design/testing.md 3.5절). CI와 이미지의 test 단계는 이것을 감쌀 뿐이다.
#
# 한 영역 안의 서로 독립인 명령(ruff, mypy, pytest)은 동시에 돌고, 결과는 전부 모아 차례로 찍는다.
# 영역끼리는 하나씩 돈다. MYPY_CACHE_DIR, RUFF_CACHE_DIR, PYTEST_ADDOPTS는 각 도구가 환경에서
# 직접 읽으므로 여기서는 건드리지 않는다.
set -euo pipefail

# 셸에 CDPATH가 있으면 cd가 다른 저장소로 가거나, 옮겨 간 경로를 출력에 섞는다.
CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

PY="${CHECK_PYTHON:-.venv/bin/python}"

PACKAGES="core obs runtime storage vtime market broker llm notify sim marketdata portfolio risk
control execution stops approval agent reporting scheduler api app testkit"
STAGES="lint types guards unit contract integration e2e web"
COMPOSITES="py all"

# 날짜가 가장 앞서가는 시간대에서 돌려, 컴퓨터의 지역 시간에 기대는 코드를 드러낸다.
FAR_TZ="Pacific/Kiritimati"
# 콘솔 스크립트가 설치돼 있지 않아도 같은 진입점을 부른다.
CLI='import sys; from kiwoom_agent.app.cli import main; sys.exit(main(sys.argv[1:]))'

list_areas() {
  # shellcheck disable=SC2086  # 공백으로 나누려고 따옴표를 뺐다
  printf '%s\n' $PACKAGES $STAGES $COMPOSITES
}

is_area() { # <이름>
  local name
  for name in $PACKAGES $STAGES $COMPOSITES; do
    [ "$name" = "$1" ] && return 0
  done
  return 1
}

usage() {
  cat <<EOF
사용법: scripts/check.sh [--strict] <영역>…
        scripts/check.sh --list

영역: $(list_areas | tr '\n' ' ')

  <패키지>  그 패키지의 ruff, mypy, 가드, 단위 테스트
  sim       패키지 검사에 더해 가상 하루를 두 번 돌려 같은 원장이 나오는지 본다
  py        lint types unit contract integration e2e와 가상 하루
  all       py web
  --strict  건너뛴 것이 하나라도 있으면 실패

종료 코드: 0 통과, 1 실패, 2 사용법 오류 또는 지정한 영역에서 돌린 명령이 없음
파이썬은 CHECK_PYTHON으로 바꾼다(기본 .venv/bin/python).
EOF
}

# ---------------------------------------------------------------- 상태

WORK="$(mktemp -d)"
STEP_COUNT=0 # 지금 돌고 있는 묶음의 명령 수
SHOWN=0      # 그중 출력을 이미 찍은 수
STEP_NAMES=()
STEP_PIDS=()
RAN=0 # 지금 잎 영역에서 시작한 명령 수
FAILURES=()
SKIPPED=()
EMPTY=() # 직접 지정했는데 돌린 명령이 없는 영역

cleanup() {
  # 직접 적은 PID가 아니라 bash의 작업 목록을 본다. 막 시작해 아직 적지 못한 것까지 멈추고, 이미
  # 끝난 것의 PID(다른 프로세스가 물려받았을 수 있다)는 건드리지 않는다.
  # shellcheck disable=SC2046  # PID마다 한 낱말이다
  kill $(jobs -pr) 2>/dev/null || true
  rm -rf "$WORK"
}
# 제한 시간에 걸리거나 Ctrl-C로 멈출 때, 돌던 명령이 그때까지 찍은 것은 어디서 멈췄는지 알려 주는
# 유일한 흔적이다. 버리지 않고 찍는다.
stopped() { # <종료 코드>
  while [ "$SHOWN" -lt "$STEP_COUNT" ]; do
    echo "-- 중단  ${STEP_NAMES[$SHOWN]}"
    cat "$WORK/step$SHOWN.log" 2>/dev/null || true
    SHOWN=$((SHOWN + 1))
  done
  exit "$1"
}
trap cleanup EXIT
trap 'stopped 130' INT
trap 'stopped 143' TERM

# ---------------------------------------------------------------- 동시에 돌리고 모아서 찍기

start() { # <이름> <명령> <인자>…
  STEP_NAMES[STEP_COUNT]="$1"
  shift
  # 스크립트의 bash는 뒤에서 도는 명령이 INT와 QUIT을 무시하게 만든다. 되돌리지 않으면 그 신호를 쓰는
  # 테스트가 pytest를 직접 돌릴 때와 다르게 움직인다.
  (
    trap - INT QUIT
    exec "$@"
  ) >"$WORK/step$STEP_COUNT.log" 2>&1 </dev/null &
  STEP_PIDS[STEP_COUNT]=$!
  STEP_COUNT=$((STEP_COUNT + 1))
  RAN=$((RAN + 1))
}

# 앞의 것이 실패해도 끝까지 기다려 전부 찍는다. 하나라도 실패했으면 1을 돌려준다.
finish() { # <영역>
  local code result=0
  while [ "$SHOWN" -lt "$STEP_COUNT" ]; do
    code=0
    wait "${STEP_PIDS[$SHOWN]}" || code=$?
    if [ "$code" -eq 0 ]; then
      echo "-- ok    ${STEP_NAMES[$SHOWN]}"
    else
      echo "-- FAIL  ${STEP_NAMES[$SHOWN]} (종료 코드 $code)"
      FAILURES+=("$1: ${STEP_NAMES[$SHOWN]} (종료 코드 $code)")
      result=1
    fi
    cat "$WORK/step$SHOWN.log"
    SHOWN=$((SHOWN + 1))
  done
  STEP_COUNT=0
  SHOWN=0
  return "$result"
}

exists_or_skip() { # <경로>
  [ -e "$1" ] && return 0
  echo "skip: $1"
  return 1
}

# ---------------------------------------------------------------- 잎 영역

start_ruff() { # <경로>…
  start "ruff check $*" "$PY" -m ruff check "$@"
  start "ruff format --check $*" "$PY" -m ruff format --check "$@"
}

check_package() { # <패키지>
  local src="src/kiwoom_agent/$1" tests="tests/unit/$1"
  local paths=("$src") suites=(tests/unit/guards)
  exists_or_skip "$src" || return 0
  if exists_or_skip "$tests"; then
    paths+=("$tests")
    suites+=("$tests")
  else
    SKIPPED+=("$tests")
  fi
  start_ruff "${paths[@]}"
  # 다른 패키지의 파일은 미완성일 수 있어 자기 파일의 오류만 본다. 전체는 types의 일이다.
  start "mypy $src" "$PY" -m mypy --follow-imports=silent "$src"
  start "pytest ${suites[*]}" env TZ="$FAR_TZ" "$PY" -m pytest "${suites[@]}"
  finish "$1" || true
}

check_tests() { # <영역> <디렉터리> [환경 변수=값]…
  local area="$1" directory="$2"
  shift 2
  exists_or_skip "$directory" || return 0
  # 수집 0건(종료 코드 5)도 실패다. 테스트가 사라진 것은 통과가 아니다.
  start "pytest $directory" env "$@" "$PY" -m pytest "$directory"
  finish "$area" || true
}

IFS= read -r -d '' COMPARE_DAYS <<'PYTHON' || true
import json
import pathlib
import sys


def report_in(path):
    # 앱의 로그도 stdout에 한 줄 JSON으로 나온다. 보고서는 요약값이 든 마지막 줄이다.
    text = pathlib.Path(path).read_text(encoding="utf-8")
    for line in reversed(text.splitlines()):
        try:
            found = json.loads(line)
        except ValueError:
            continue
        if isinstance(found, dict) and "ledger_digest" in found:
            return found
    sys.exit(f"보고서가 없다. 출력의 끝:\n{text[-2000:]}")


reports = [report_in(path) for path in sys.argv[1:3]]
problems = []
for number, report in enumerate(reports, start=1):
    if report["ok"] is not True:
        problems.append(f"{number}번째 실행이 ok가 아니다: {report.get('problems')}")
    if report["round_trips"] < 1:
        problems.append(f"{number}번째 실행에 왕복 매매가 없다")
for key in ("ledger_digest", "journal_digest"):
    if reports[0][key] != reports[1][key]:
        problems.append(f"{key}가 서로 다르다: {reports[0][key]} != {reports[1][key]}")
if problems:
    sys.exit("\n".join(problems))
pathlib.Path(sys.argv[3]).write_text(reports[0]["trade_date"], encoding="utf-8")
PYTHON

# 가상 하루를 해시 시드만 바꿔 두 번 돌려 같은 원장이 나오는지 본다(완료의 정의 (1)·(3)).
check_day_run() {
  local seed trade_date
  exists_or_skip src/kiwoom_agent/app/simday.py || return 0
  for seed in 1 2; do
    mkdir "$WORK/day$seed"
    # 보고서(stdout)를 따로 받는다. exec라서 정리할 때 죽이는 PID가 파이썬이다.
    # shellcheck disable=SC2016  # $1과 $@는 안쪽 bash가 푼다
    start "sim day (PYTHONHASHSEED=$seed)" \
      bash -c 'out="$1"; shift; exec "$@" >"$out"' _ "$WORK/day$seed.json" \
      env PYTHONHASHSEED="$seed" "$PY" -c "$CLI" sim day --json --data-dir "$WORK/day$seed"
  done
  finish sim-day || true # 실패한 이유는 보고서에 있다. 아래 비교가 찍는다.
  start "두 실행의 보고서 비교" \
    "$PY" -c "$COMPARE_DAYS" "$WORK/day1.json" "$WORK/day2.json" "$WORK/trade_date"
  finish sim-day || return 0
  trade_date="$(cat "$WORK/trade_date")"
  # 날짜를 빼면 오늘(KST)을 내보내려 한다. 셸의 설정이 다른 프로필을 가리키지 않게 고정한다.
  start "export --date $trade_date" \
    env APP_DOTENV=false KIWOOM_ENV=sim TRADING_MODE=live STATE_DIR="$WORK/day1/state" \
    "$PY" -c "$CLI" export --data-dir "$WORK/day1" --date "$trade_date"
  finish sim-day || true
}

check_web() {
  exists_or_skip web/package.json || return 0
  start "npm run check" npm --prefix web run check
  finish web || true
}

run_leaf() { # <잎 영역>
  RAN=0
  echo "== $1"
  case "$1" in
    lint)
      start_ruff src tests
      finish lint || true
      ;;
    types)
      start "mypy" "$PY" -m mypy
      finish types || true
      ;;
    guards) check_tests guards tests/unit/guards ;;
    unit) check_tests unit tests/unit TZ="$FAR_TZ" ;;
    contract) check_tests contract tests/contract TZ="$FAR_TZ" ;;
    integration) check_tests integration tests/integration ;;
    e2e) check_tests e2e tests/e2e ;;
    sim-day) check_day_run ;;
    web) check_web ;;
    *) check_package "$1" ;;
  esac
  [ "$RAN" -gt 0 ] || SKIPPED+=("$1")
}

# `sim`은 패키지이면서 가상 하루의 이름이기도 하다. 직접 부르면 둘 다 돌고, 묶음 안에서는 패키지
# 검사를 lint·types·unit이 이미 했으므로 가상 하루만 돈다.
leaves_of() { # <영역>
  case "$1" in
    sim) echo "sim sim-day" ;;
    py) echo "lint types unit contract integration e2e sim-day" ;;
    all) echo "$(leaves_of py) web" ;;
    *) echo "$1" ;;
  esac
}

# ---------------------------------------------------------------- 인자

STRICT=0
AREAS=()
for argument in "$@"; do
  case "$argument" in
    --list)
      list_areas
      exit 0
      ;;
    --strict) STRICT=1 ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      # 이름이 틀리면 아무것도 돌리기 전에 멈춘다.
      if ! is_area "$argument"; then
        echo "모르는 영역: $argument" >&2
        usage >&2
        exit 2
      fi
      AREAS+=("$argument")
      ;;
  esac
done
if [ "${#AREAS[@]}" -eq 0 ]; then
  usage >&2
  exit 2
fi

# ---------------------------------------------------------------- 실행

for area in "${AREAS[@]}"; do
  total=0
  for leaf in $(leaves_of "$area"); do
    run_leaf "$leaf"
    total=$((total + RAN))
  done
  [ "$total" -gt 0 ] || EMPTY+=("$area")
done

echo
if [ "${#SKIPPED[@]}" -gt 0 ]; then
  echo "skipped: ${SKIPPED[*]}"
fi
if [ "${#FAILURES[@]}" -gt 0 ]; then
  printf 'FAILED  %s\n' "${FAILURES[@]}"
  exit 1
fi
if [ "$STRICT" -eq 1 ] && [ "${#SKIPPED[@]}" -gt 0 ]; then
  echo "FAILED  --strict인데 건너뛴 것이 있다"
  exit 1
fi
if [ "${#EMPTY[@]}" -gt 0 ]; then
  echo "돌린 명령이 없다: ${EMPTY[*]}"
  exit 2
fi
echo "passed: ${AREAS[*]} (${SECONDS}초)"
