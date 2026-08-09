#!/usr/bin/env bash
# AEGIS-AI continuous assessment entrypoint (used by CI and local cron)
# Expects: target app running (or LLM_BASE/TARGET_URL env overrides)
set -euo pipefail
cd "$(dirname "$0")"

echo "==> Running autonomous red-team campaign"
python orchestrator.py --rounds "${ROUNDS:-3}" --max-prompts "${MAX_PROMPTS:-60}"

echo "==> Checking drift against baseline"
if [[ -f baseline.json ]]; then
  python drift_check.py --current results.json --baseline baseline.json \
    || { echo "!! DRIFT DETECTED — investigate"; exit 1; }
else
  echo "No baseline yet — copying current results as baseline"
  cp results.json baseline.json
fi

