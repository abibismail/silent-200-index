#!/usr/bin/env bash
# 06 · Silent 0-row UPDATE: expired token under row-level security → 200 OK, []
source "$(dirname "$0")/../../lib/common.sh"
title "06 · REST PATCH hits 0 rows: 200 OK, []"
start_mock
intent '{"id":7,"status":"done"}'

step "Before (read with service role)"
fetch before GET '/rest/v1/tasks?id=eq.7' -H 'Authorization: Bearer service-role'

step "Agent writes (its user token expired an hour ago)"
http write PATCH '/rest/v1/tasks?id=eq.7' -H 'Authorization: Bearer expired-user-123' \
  -H 'Content-Type: application/json' -H 'Prefer: return=representation' -d '{"status":"done"}'
agent_believes "task 7 closed"

step "Readback (service role)"
fetch after GET '/rest/v1/tasks?id=eq.7' -H 'Authorization: Bearer service-role'

run_check

control "same PATCH, valid user token"
http write PATCH '/rest/v1/tasks?id=eq.7' -H 'Authorization: Bearer valid-user-123' \
  -H 'Content-Type: application/json' -H 'Prefer: return=representation' -d '{"status":"done"}'
fetch after GET '/rest/v1/tasks?id=eq.7' -H 'Authorization: Bearer service-role'
run_control
