#!/usr/bin/env bash
# Shared helpers for cases/*/repro.sh. Needs only bash, curl and python3 (stdlib).
set -euo pipefail

LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CASE_DIR="$(cd "$(dirname "${BASH_SOURCE[1]}")" && pwd)"
WORK="$(mktemp -d)"
MOCK_PID=""

if [ -t 1 ]; then B=$'\033[1m' D=$'\033[2m' Y=$'\033[33m' X=$'\033[0m'; else B="" D="" Y="" X=""; fi

cleanup() {
  if [ -n "$MOCK_PID" ]; then kill "$MOCK_PID" 2>/dev/null || true; wait "$MOCK_PID" 2>/dev/null || true; fi
  rm -rf "$WORK"
}
trap cleanup EXIT

title() { printf '%s%s%s\n' "$B" "$*" "$X"; }
step()  { printf '\n%s── %s%s\n' "$B" "$*" "$X"; }
note()  { printf '%s%s%s\n' "$D" "$*" "$X"; }

# Start ./server.py on a free port; sets BASE.
start_mock() {
  PYTHONPATH="$LIB" python3 "$CASE_DIR/server.py" >"$WORK/port" 2>"$WORK/server.log" &
  MOCK_PID=$!
  for _ in $(seq 1 100); do [ -s "$WORK/port" ] && break; sleep 0.05; done
  [ -s "$WORK/port" ] || { echo "mock server failed to start:"; cat "$WORK/server.log"; exit 2; }
  BASE="http://127.0.0.1:$(head -1 "$WORK/port")"
}

# What the agent was asked to achieve.
intent() { printf '%s' "$1" >"$WORK/intent.json"; }

# http NAME METHOD PATH [curl args...]
# Prints the raw response (status line, headers, body); saves body to $WORK/NAME.json.
http() {
  local name=$1 method=$2 path=$3; shift 3
  note "\$ curl -i -X $method $BASE$path $*"
  curl -sS -X "$method" "$BASE$path" -D "$WORK/$name.headers" -o "$WORK/$name.json" "$@"
  tr -d '\r' <"$WORK/$name.headers"
  if [ -s "$WORK/$name.json" ]; then cat "$WORK/$name.json"; echo; else note "(empty body)"; fi
}

# fetch NAME METHOD PATH [curl args...] — readback: body only.
fetch_q() {
  local name=$1 method=$2 path=$3; shift 3
  curl -sS -f -X "$method" "$BASE$path" -o "$WORK/$name.json" "$@"
}
fetch() {
  fetch_q "$@"
  note "$2 $3 →"
  cat "$WORK/$1.json"; echo
}

# json_get NAME KEY — top-level field of a saved body.
json_get() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$WORK/$1.json" "$2"; }

# combine OUT key=NAME ... — build {key: <NAME.json>} for multi-resource readbacks.
combine() {
  local out=$1; shift
  python3 - "$WORK" "$out" "$@" <<'PY'
import json, sys, pathlib
w = pathlib.Path(sys.argv[1])
d = {k: json.loads((w / f"{v}.json").read_text()) for k, v in (a.split("=", 1) for a in sys.argv[3:])}
(w / f"{sys.argv[2]}.json").write_text(json.dumps(d))
PY
}

agent_believes() {
  local status
  status=$(head -1 "$WORK/write.headers" | tr -d '\r')
  printf '%s%s → agent: "%s" ✓ moves on%s\n' "$Y" "$status" "$*" "$X"
}

server_log() {
  if [ -s "$WORK/server.log" ]; then note "server-side log (never reaches the agent):"; note "$(cat "$WORK/server.log")"; fi
}

# Green control: the same check.py must PASS on a write that really landed.
control() { step "Green control: $*"; }
run_control() { python3 "$LIB/verify.py" "$CASE_DIR/check.py" "$WORK" --expect-pass; }

run_check() {
  step "Deterministic post-write readback check (check.py)"
  python3 "$LIB/verify.py" "$CASE_DIR/check.py" "$WORK"
}
