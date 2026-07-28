#!/usr/bin/env bash
# Mirror agent stop / response into session-vault inbox (Cursor hook).
# Reads JSON on stdin; never touches product git remotes.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# Prefer SESSION_VAULT; else sibling session-vault; else ~/session-vault
if [[ -n "${SESSION_VAULT:-}" ]]; then
  VAULT="$(cd "$SESSION_VAULT" && pwd)"
elif [[ -d "$SCRIPT_DIR/../../../session-vault" ]]; then
  # session-dev/.cursor/hooks → ../../.. = Developer (studio) or parent of export
  CANDIDATE="$(cd "$SCRIPT_DIR/../../.." && pwd)/session-vault"
  if [[ -d "$CANDIDATE" ]]; then
    VAULT="$CANDIDATE"
  else
    VAULT="${HOME}/session-vault"
  fi
elif [[ -d "${HOME}/session-vault" ]]; then
  VAULT="${HOME}/session-vault"
else
  VAULT="${HOME}/session-vault"
  mkdir -p "$VAULT/inbox"
fi

INBOX="$VAULT/inbox"
mkdir -p "$INBOX"

payload="$(cat || true)"
ts="$(date -u +%Y%m%dT%H%M%SZ)"

tmp="$INBOX/event-$ts-$$.json"
cat > "$tmp" <<EOF
$payload
EOF

# Normalize via python
python3 - "$tmp" "$INBOX" <<'PY'
import json, sys, hashlib
from pathlib import Path
from datetime import datetime, timezone

src, inbox = Path(sys.argv[1]), Path(sys.argv[2])
try:
    data = json.loads(src.read_text() or "{}")
except Exception:
    data = {"raw": src.read_text()[:20000]}

chat = (
    data.get("conversation_id")
    or data.get("composerId")
    or data.get("chatId")
    or data.get("generation_id")
    or "unknown"
)
text = data.get("text") or data.get("output") or data.get("response") or ""
if isinstance(text, dict):
    text = json.dumps(text)[:20000]
elif isinstance(text, str) and len(text) > 50000:
    text = text[:50000] + "\n…[truncated]"

day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
out_dir = inbox / day
out_dir.mkdir(parents=True, exist_ok=True)
h = hashlib.sha1(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()[:10]
out = out_dir / f"{chat}-{h}.json"
record = {
    "mirrored_at": datetime.now(timezone.utc).isoformat(),
    "chat_id": chat,
    "event": data.get("hook_event_name") or data.get("event") or "unknown",
    "cwd": data.get("cwd") or data.get("workspace_roots"),
    "excerpt": text[:8000] if text else None,
    "payload_keys": list(data.keys()) if isinstance(data, dict) else [],
}
cap = json.dumps(data, default=str)
if len(cap) > 200_000:
    record["payload_truncated"] = True
    record["payload"] = {"_truncated": cap[:200000]}
else:
    record["payload"] = data
out.write_text(json.dumps(record, indent=2, default=str) + "\n")
src.unlink(missing_ok=True)
print(f"mirrored {out}")
PY
