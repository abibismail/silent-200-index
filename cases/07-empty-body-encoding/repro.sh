#!/usr/bin/env bash
# 07 · Empty 200 body + charset mangling + silent truncation
source "$(dirname "$0")/../../lib/common.sh"
title "07 · Save note: 200 OK, empty body, stored text mangled"
start_mock
intent '{"id":"n1","body":"Café menu: crème brûlée, 2 × espresso ✓"}'

step "Before"
note "GET /api/notes/n1 → 404 (note does not exist yet)"

step "Agent writes"
http write POST /api/notes -H 'Content-Type: application/json' \
  -d '{"id":"n1","body":"Café menu: crème brûlée, 2 × espresso ✓"}'
agent_believes "note saved"

step "Readback"
fetch after GET /api/notes/n1
server_log

run_check

control "same note, endpoint that decodes UTF-8 and does not truncate"
http write POST /api/v2/notes -H 'Content-Type: application/json' \
  -d '{"id":"n1","body":"Café menu: crème brûlée, 2 × espresso ✓"}'
fetch after GET /api/notes/n1
run_control
