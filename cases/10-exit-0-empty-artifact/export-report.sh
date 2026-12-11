#!/usr/bin/env bash
# No `set -o pipefail`: the pipeline's exit status is gzip's, not the exporter's.
python3 "$(dirname "$0")/dump_orders.py" | gzip > "$1"
