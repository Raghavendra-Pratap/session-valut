#!/usr/bin/env bash
# First-run setup for Session Vault (clone-ready).
# Usage:
#   bash scripts/setup.sh
#   SESSION_VAULT=~/my-vault bash scripts/setup.sh
#   bash scripts/setup.sh --hooks --schedule
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

WITH_HOOKS=0
WITH_SCHEDULE=0
SKIP_BUILD=0
for arg in "$@"; do
  case "$arg" in
    --hooks) WITH_HOOKS=1 ;;
    --schedule) WITH_SCHEDULE=1 ;;
    --skip-build) SKIP_BUILD=1 ;;
    -h|--help)
      echo "Usage: bash scripts/setup.sh [--hooks] [--schedule] [--skip-build]"
      exit 0
      ;;
  esac
done

export SESSION_VAULT="${SESSION_VAULT:-$HOME/session-vault}"

echo "==> Session Vault setup"
echo "    repo:  $ROOT"
echo "    vault: $SESSION_VAULT"
echo

# Optional local env file for humans (not required by Python if SESSION_VAULT is exported)
if [[ ! -f "$ROOT/.env" ]]; then
  if cp "$ROOT/.env.example" "$ROOT/.env" 2>/dev/null; then
    if command -v sed >/dev/null; then
      sed -i.bak "s|^SESSION_VAULT=.*|SESSION_VAULT=$SESSION_VAULT|" "$ROOT/.env" 2>/dev/null && rm -f "$ROOT/.env.bak" || true
    fi
    echo "Wrote $ROOT/.env"
  else
    echo "NOTE: could not write $ROOT/.env — export SESSION_VAULT in your shell instead"
  fi
fi

echo "==> Bootstrap empty vault"
python3 "$ROOT/scripts/bootstrap_vault.py" --vault "$SESSION_VAULT"

if [[ "$SKIP_BUILD" -eq 0 ]]; then
  echo "==> Build Mapper UI"
  export PATH="/opt/homebrew/opt/node@22/bin:/usr/local/bin:$PATH"
  if ! command -v npm >/dev/null; then
    echo "ERROR: npm not found. Install Node 20+ and re-run." >&2
    exit 1
  fi
  (cd "$ROOT/ui" && npm ci && npm run build)
fi

if [[ "$WITH_HOOKS" -eq 1 ]]; then
  echo "==> Install continuous user hooks"
  bash "$ROOT/scripts/install_hooks.sh" user
fi

if [[ "$WITH_SCHEDULE" -eq 1 ]]; then
  echo "==> Install hourly scrape schedule"
  bash "$ROOT/scripts/install_scrape_schedule.sh"
fi

echo
echo "Done. Next:"
echo "  export SESSION_VAULT=\"$SESSION_VAULT\""
echo "  python3 scripts/scrape_cursor.py --all"
echo "  python3 scripts/link_products.py"
echo "  bash scripts/start_vault_api.sh"
echo "  open http://127.0.0.1:\$(cat run/vault_api.port)/"
echo
echo "Continuous updates:"
echo "  bash scripts/install_hooks.sh user          # live inbox mirror"
echo "  bash scripts/install_scrape_schedule.sh     # hourly full scrape (macOS)"
echo
echo "Never commit \$SESSION_VAULT transcripts to public remotes."
