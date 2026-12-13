#!/usr/bin/env bash
# 03 · Async webhook returns 200 + runUuid before the workflow runs (and fails)
source "$(dirname "$0")/../../lib/common.sh"
title "03 · Async webhook: 200 OK + runUuid, run fails afterwards"
start_mock
intent '{"contact_id":42,"stage":"customer"}'

step "Before"
fetch before GET /contacts/42

step "Agent writes"
http write POST /webhook/sync-crm -H 'Content-Type: application/json' -d '{"contact_id":42,"stage":"customer"}'
agent_believes "CRM updated"

step "Readback (follow the runUuid until it settles, then read the contact)"
follow_run() {
  RUN=$(json_get write runUuid)
  for _ in $(seq 1 60); do
    fetch_q run GET "/runs/$RUN"
    s=$(json_get run status)
    note "  run status: $s"
    case "$s" in queued|running) sleep 0.05 ;; *) break ;; esac
  done
}
follow_run
fetch contact GET /contacts/42
combine after run=run contact=contact
server_log

run_check

control "same webhook, CRM connection is valid"
intent '{"contact_id":43,"stage":"customer"}'
http write POST /webhook/sync-crm -H 'Content-Type: application/json' -d '{"contact_id":43,"stage":"customer"}'
follow_run
fetch contact GET /contacts/43
combine after run=run contact=contact
run_control
