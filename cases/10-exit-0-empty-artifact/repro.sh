#!/usr/bin/env bash
# 10 · CLI / agent tool exits 0 with an empty artifact
source "$(dirname "$0")/../../lib/common.sh"
title "10 · Tool run: 200 OK, exit_code 0, artifact empty"
start_mock
intent '{"min_rows":1}'
OUT="$WORK/report.csv.gz"

step "Before"
note "$OUT does not exist"

step "Agent writes (asks the tool runner to export the orders report)"
http write POST /tools/run -H 'Content-Type: application/json' -d "{\"tool\":\"export_report\",\"output\":\"$OUT\"}"
agent_believes "report exported"

step "Readback (inspect the artifact itself)"
inspect_artifact() {
  python3 - "$OUT" >"$WORK/after.json" <<'PY'
import gzip, json, os, sys
p = sys.argv[1]
ok = os.path.exists(p)
lines = gzip.open(p, "rt").read().splitlines() if ok else []
print(json.dumps({"exists": ok, "bytes": os.path.getsize(p) if ok else 0, "data_rows": max(len(lines) - 1, 0)}))
PY
}
inspect_artifact
note "stat + gunzip $OUT →"; cat "$WORK/after.json"
server_log

run_check

control "same export, REPORT_DB declared to the tool runner"
python3 -c 'import sqlite3,sys; d=sqlite3.connect(sys.argv[1]); d.execute("CREATE TABLE orders(id,sku,qty)"); d.execute("INSERT INTO orders VALUES(?,?,?)",(1,"SKU-9",3)); d.commit()' "$WORK/report.db"
http write POST /tools/run -H 'Content-Type: application/json' \
  -d "{\"tool\":\"export_report\",\"output\":\"$OUT\",\"env\":{\"REPORT_DB\":\"$WORK/report.db\"}}"
inspect_artifact
cat "$WORK/after.json"
run_control
