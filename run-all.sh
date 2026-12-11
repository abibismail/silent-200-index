#!/usr/bin/env bash
# Run every case. Each repro.sh exits 0 only if it showed a 200 OK AND its readback check caught the lie.
set -uo pipefail
cd "$(dirname "$0")"
pass=0 fail=0
for r in cases/*/repro.sh; do
  if bash "$r"; then pass=$((pass + 1)); else fail=$((fail + 1)); echo "!! $r did not reproduce"; fi
  echo
done
echo "$pass reproduced, $fail failed"
[ "$fail" -eq 0 ]
