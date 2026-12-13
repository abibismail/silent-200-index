#!/usr/bin/env bash
# 04 · Payment confirm returns 200 with status requires_action: nothing was charged
source "$(dirname "$0")/../../lib/common.sh"
title "04 · Payment soft-failure: 200 OK, status=requires_action"
start_mock
intent '{"invoice":"in_demo_001","amount":4900}'

step "Before"
fetch before GET /v1/invoices/in_demo_001

step "Agent writes"
http write POST /v1/payment_intents/pi_demo_001/confirm -d 'payment_method=pm_card_3ds_required'
agent_believes "invoice paid"

step "Readback"
fetch after GET /v1/invoices/in_demo_001

run_check

control "same invoice, card that needs no 3-D Secure challenge"
http write POST /v1/payment_intents/pi_demo_001/confirm -d 'payment_method=pm_card_visa'
fetch after GET /v1/invoices/in_demo_001
run_control
