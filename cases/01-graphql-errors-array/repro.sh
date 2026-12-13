#!/usr/bin/env bash
# 01 · GraphQL errors[] behind HTTP 200 (Shopify Admin, GitHub v4, Linear, ...)
source "$(dirname "$0")/../../lib/common.sh"
title "01 · GraphQL mutation fails inside a 200 OK"
start_mock
intent '{"title":"Classic Tee (Summer Edition)"}'
Q='{"query":"{ product(id: \"gid://shopify/Product/1\") { title } }"}'

step "Before"
fetch before POST /admin/api/graphql.json -H 'Content-Type: application/json' -d "$Q"

step "Agent writes"
http write POST /admin/api/graphql.json -H 'Content-Type: application/json' \
  -d '{"query":"mutation { productUpdate(input: {id: \"gid://shopify/Product/1\", title: \"Classic Tee (Summer Edition)\"}) { product { title } userErrors { field message } } }"}'
agent_believes "product renamed"

step "Readback"
fetch after POST /admin/api/graphql.json -H 'Content-Type: application/json' -d "$Q"

run_check

control "same mutation, token has write_products"
http write POST /admin/api/graphql.json -H 'Content-Type: application/json' -H 'X-Shopify-Access-Token: has-write-products' \
  -d '{"query":"mutation { productUpdate(input: {id: \"gid://shopify/Product/1\", title: \"Classic Tee (Summer Edition)\"}) { product { title } userErrors { field message } } }"}'
fetch after POST /admin/api/graphql.json -H 'Content-Type: application/json' -d "$Q"
run_control
