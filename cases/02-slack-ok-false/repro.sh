#!/usr/bin/env bash
# 02 · Slack Web API returns 200 with {"ok": false}
source "$(dirname "$0")/../../lib/common.sh"
title "02 · Slack chat.postMessage: 200 OK, ok:false"
start_mock
intent '{"channel":"C0DEPLOYS","text":"Deploy v2.4.1 finished"}'

step "Before"
fetch before GET '/api/conversations.history?channel=C0DEPLOYS'

step "Agent writes"
http write POST /api/chat.postMessage -H 'Content-Type: application/json' \
  -d '{"channel":"C0DEPLOYS","text":"Deploy v2.4.1 finished"}'
agent_believes "team notified"

step "Readback"
fetch after GET '/api/conversations.history?channel=C0DEPLOYS'

run_check

control "same message, channel the bot is a member of"
http write POST /api/chat.postMessage -H 'Content-Type: application/json' \
  -d '{"channel":"C0RELEASES","text":"Deploy v2.4.1 finished"}'
fetch after GET '/api/conversations.history?channel=C0RELEASES'
run_control
