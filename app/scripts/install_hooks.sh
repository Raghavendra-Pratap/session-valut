#!/usr/bin/env bash
# Install Session Vault continuous-mirror Cursor hooks.
# Usage:
#   bash scripts/install_hooks.sh user      # every Cursor window (recommended for cloners)
#   bash scripts/install_hooks.sh workspace # this repo's .cursor/hooks.json only
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MODE="${1:-user}"
HOOK_SRC="$ROOT/.cursor/hooks/mirror-event.sh"
VAULT="${SESSION_VAULT:-$HOME/session-vault}"

chmod +x "$HOOK_SRC"
chmod +x "$ROOT/scripts/"*.py 2>/dev/null || true
chmod +x "$ROOT/scripts/"*.sh 2>/dev/null || true

HOOK_JSON_SNIPPET=$(cat <<EOF
{
  "version": 1,
  "hooks": {
    "afterAgentResponse": [
      { "command": "$HOOK_SRC" }
    ],
    "stop": [
      { "command": "$HOOK_SRC" }
    ],
    "sessionEnd": [
      { "command": "$HOOK_SRC" }
    ]
  }
}
EOF
)

if [[ "$MODE" == "workspace" ]]; then
  mkdir -p "$ROOT/.cursor/hooks"
  # keep mirror script in place
  cat > "$ROOT/.cursor/hooks.json" <<EOF
{
  "version": 1,
  "hooks": {
    "afterAgentResponse": [
      { "command": "./.cursor/hooks/mirror-event.sh" }
    ],
    "stop": [
      { "command": "./.cursor/hooks/mirror-event.sh" }
    ],
    "sessionEnd": [
      { "command": "./.cursor/hooks/mirror-event.sh" }
    ]
  }
}
EOF
  echo "Installed workspace hooks: $ROOT/.cursor/hooks.json"
  echo "Open this folder as a Cursor workspace (or multi-root that includes it), then reload."
  echo "Events → \$SESSION_VAULT/inbox (default: $VAULT/inbox)"
  exit 0
fi

# user mode
mkdir -p "$HOME/.cursor/hooks"
cp "$HOOK_SRC" "$HOME/.cursor/hooks/session-mirror-event.sh"
chmod +x "$HOME/.cursor/hooks/session-mirror-event.sh"

# Write a small wrapper that exports SESSION_VAULT if set in a dotenv next to repo
WRAPPER="$HOME/.cursor/hooks/session-mirror-event.sh"
# Ensure wrapper uses env; mirror script already resolves SESSION_VAULT
USER_HOOKS="$HOME/.cursor/hooks.json"
if [[ -f "$USER_HOOKS" ]]; then
  echo "NOTE: $USER_HOOKS already exists — merge manually."
  echo "Add under hooks.afterAgentResponse / stop / sessionEnd:"
  echo "  { \"command\": \"$WRAPPER\" }"
  echo
  echo "Suggested full file if you have no other hooks:"
  echo "$HOOK_JSON_SNIPPET" | sed "s|$HOOK_SRC|$WRAPPER|g"
else
  echo "$HOOK_JSON_SNIPPET" | sed "s|$HOOK_SRC|$WRAPPER|g" > "$USER_HOOKS"
  echo "Installed $USER_HOOKS"
fi

# Persist vault hint for the user
ENV_HINT="$HOME/.cursor/session-vault.env"
if [[ ! -f "$ENV_HINT" ]]; then
  cat > "$ENV_HINT" <<EOF
# Sourced by optional shell profile; Cursor hooks read SESSION_VAULT from the environment
# if you export it in ~/.zshrc:
#   export SESSION_VAULT="$VAULT"
export SESSION_VAULT="$VAULT"
EOF
  echo "Wrote $ENV_HINT — add to ~/.zshrc:  source $ENV_HINT"
fi

echo
echo "Reload Cursor (or restart) for user hooks."
echo "Continuous events land in: $VAULT/inbox/"
echo "Full Mapper catalog still needs periodic scrape (see scripts/install_scrape_schedule.sh)."
