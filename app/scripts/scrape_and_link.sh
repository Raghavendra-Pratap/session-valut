#!/usr/bin/env bash
# One-shot scrape + relink (used by LaunchAgent / cron).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export SESSION_VAULT="${SESSION_VAULT:-$HOME/session-vault}"
python3 "$ROOT/scripts/bootstrap_vault.py" --vault "$SESSION_VAULT" >/dev/null
python3 "$ROOT/scripts/scrape_cursor.py" --all
python3 "$ROOT/scripts/link_products.py"
