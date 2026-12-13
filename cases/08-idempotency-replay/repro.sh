#!/usr/bin/env bash
# 08 · Idempotency replay on a gateway that caches by key only: old response returned, new delta never applied
# Gateway-dependent. Stripe compares parameters and returns an error instead (shown at the end).
source "$(dirname "$0")/../../lib/common.sh"
title "08 · Idempotency replay (key-only gateway cache): 200 OK, old credit returned"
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

control "same credit, fresh idempotency key"
http write POST /v1/accounts/acct_1/credits -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: credit-inv-881-adj-2' -d '{"amount":2500,"reason":"inv-881 adjustment"}'
fetch after GET /v1/accounts/acct_1
run_control

step "Contrast: a gateway that compares parameters (Stripe's documented behaviour) fails loudly"
http loud POST /param-checking/v1/accounts/acct_1/credits -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: credit-inv-881' -d '{"amount":2500,"reason":"inv-881 adjustment"}'
head -1 "$WORK/loud.headers" | grep -q ' 400 ' || { echo "expected a loud 400"; exit 1; }
note "not a silent 200: the caller sees the error without any readback"
