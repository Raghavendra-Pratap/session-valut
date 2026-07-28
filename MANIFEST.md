# MANIFEST — session-vault

| Field | Value |
|-------|-------|
| Last sync | 2026-07-28T16:18:58Z |
| Synced by | `export-session-vault.sh` |
| Source code | `session-dev/` |
| Data (NOT exported) | local `SESSION_VAULT` only |
| Public docs | README.md · PRIVACY.md |

## Contents

| Export path | Source |
|-------------|--------|
| `README.md` / `PRIVACY.md` | public GitHub docs |
| `app/scripts/` · `app/ui/` | session-dev |
| `contracts/` · `product/` | product packet (no STATUS/EXPORT) |

## Verification before push

```bash
# Must print nothing:
rg -n 'by-workspace|assignments\.json|/Users/' --glob '!**/*.md' . || true
test ! -d session-vault
test ! -d app/by-workspace
cd app/ui && npm ci && npm run build
```
