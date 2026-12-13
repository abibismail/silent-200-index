#!/usr/bin/env bash
# 05 · Partial-success batch: 200 OK for the batch, 2 of 3 records rejected
source "$(dirname "$0")/../../lib/common.sh"
title "05 · Batch subscribe: 200 OK, error_count=2"
start_mock
intent '{"emails":["bob@example.org","carl@example","dee@mailinator.com"]}'

step "Before"
fetch before GET /3.0/lists/a1b2c3/members

step "Agent writes"
http write POST /3.0/lists/a1b2c3 -H 'Content-Type: application/json' -d '{"members":[
  {"email_address":"bob@example.org","status":"subscribed"},
  {"email_address":"carl@example","status":"subscribed"},
  {"email_address":"dee@mailinator.com","status":"subscribed"}],"update_existing":true}'
agent_believes "3 contacts subscribed"

step "Readback"
fetch after GET /3.0/lists/a1b2c3/members

run_check

control "batch where every address is valid"
intent '{"emails":["eve@example.org","finn@example.net"]}'
http write POST /3.0/lists/a1b2c3 -H 'Content-Type: application/json' -d '{"members":[
  {"email_address":"eve@example.org","status":"subscribed"},
  {"email_address":"finn@example.net","status":"subscribed"}],"update_existing":true}'
fetch after GET /3.0/lists/a1b2c3/members
run_control
