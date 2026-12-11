#!/usr/bin/env bash
# 08 · Idempotency replay: reused key returns the old response, new delta never applied
source "$(dirname "$0")/../../lib/common.sh"
title "08 · Idempotency replay: 200 OK, old credit returned"
start_mock
intent '{"amount":2500}'

step "Before"
fetch before GET /v1/accounts/acct_1

step "Agent writes (a second, larger credit; key derived from the invoice id again)"
http write POST /v1/accounts/acct_1/credits -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: credit-inv-881' -d '{"amount":2500,"reason":"inv-881 adjustment"}'
agent_believes "2500 credited"

step "Readback"
fetch after GET /v1/accounts/acct_1

run_check
