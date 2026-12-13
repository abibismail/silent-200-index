#!/usr/bin/env bash
# 09 · Swallowed DB error behind an API gateway: 200 {"success": true, "data": null}
source "$(dirname "$0")/../../lib/common.sh"
title "09 · Gateway swallows NOT NULL violation: 200 OK, success:true"
start_mock
intent '{"ref":"ext-77","sku":"SKU-9","qty":3}'

step "Before"
fetch before GET '/v1/orders?ref=ext-77'

step "Agent writes (sends customerId; the backend expects customer_id)"
http write POST /v1/orders -H 'Content-Type: application/json' \
  -d '{"ref":"ext-77","customerId":"cus_9","sku":"SKU-9","qty":3}'
agent_believes "order placed"

step "Readback"
fetch after GET '/v1/orders?ref=ext-77'
server_log

run_check

control "same order, correct field name"
http write POST /v1/orders -H 'Content-Type: application/json' \
  -d '{"ref":"ext-77","customer_id":"cus_9","sku":"SKU-9","qty":3}'
fetch after GET '/v1/orders?ref=ext-77'
run_control
