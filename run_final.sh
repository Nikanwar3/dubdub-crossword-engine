#!/usr/bin/env bash
# Runs the 3-day held-out final evaluation, using whichever creator_strategy.json
# the training loop converged to. No further self-editing happens here.
set -euo pipefail
cd "$(dirname "$0")/src"
python3 -u orchestrator.py --mode final
