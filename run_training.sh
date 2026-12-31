#!/usr/bin/env bash
# THE one command: runs all 5 self-improvement training rounds end-to-end.
# Reads/writes state/creator_strategy.json and appends to improvement_log.md
# automatically -- no manual editing between rounds.
set -euo pipefail
cd "$(dirname "$0")/src"
python3 -u orchestrator.py --mode train --rounds 5
