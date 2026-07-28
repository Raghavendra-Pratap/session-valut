#!/usr/bin/env bash
# Start Session Vault mapper as a daemon (survives Cursor shell teardown).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUN="$ROOT/run"
LOG="$ROOT/logs/vault_api.log"
mkdir -p "$RUN" "$ROOT/logs"

# Default vault for cloners; studio sibling still wins inside Python if unset + exists
if [[ -z "${SESSION_VAULT:-}" ]]; then
  if [[ -d "$(dirname "$ROOT")/session-vault" ]]; then
    export SESSION_VAULT="$(cd "$(dirname "$ROOT")/session-vault" && pwd)"
  else
    export SESSION_VAULT="$HOME/session-vault"
  fi
fi
python3 "$ROOT/scripts/bootstrap_vault.py" --vault "$SESSION_VAULT" >/dev/null

# Reuse if healthy
if [[ -f "$RUN/vault_api.port" ]]; then
  PORT="$(cat "$RUN/vault_api.port" 2>/dev/null || true)"
  if [[ -n "${PORT:-}" ]] && curl -sf "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then
    echo "Already up  http://127.0.0.1:${PORT}/"
    exit 0
  fi
fi

# Optional explicit port: ./start_vault_api.sh 8790
EXTRA=()
if [[ "${1:-}" =~ ^[0-9]+$ ]]; then
  EXTRA+=("$1")
fi

python3 "$ROOT/scripts/vault_api.py" --daemon ${EXTRA[@]+"${EXTRA[@]}"}

# Parent exits immediately after fork; wait for child to bind
for _ in $(seq 1 20); do
  if [[ -f "$RUN/vault_api.port" ]]; then
    PORT="$(cat "$RUN/vault_api.port")"
    if curl -sf "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then
      echo "Session Vault Mapper  http://127.0.0.1:${PORT}/"
      echo "pid $(cat "$RUN/vault_api.pid" 2>/dev/null || echo '?')  log $LOG"
      echo "vault $SESSION_VAULT"
      exit 0
    fi
  fi
  sleep 0.25
done

echo "Failed to start — see $LOG" >&2
tail -40 "$LOG" >&2 || true
exit 1
