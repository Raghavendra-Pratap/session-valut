# Errors — session-vault Mapper API

Local-only API. Errors are JSON `{ "error": "<message>" }`.

| HTTP | When |
|------|------|
| 400 | Bad composer/workspace id; malformed JSON body |
| 404 | Session or workspace missing from vault |
| 405 | Wrong method |
| 500 | Unexpected (check `session-dev/logs/vault_api.log`) |

## Operator notes

- Empty catalog usually means scrape has not run or `SESSION_VAULT` path is wrong.
- Session 200 with sparse `edits` means Cursor blobs unavailable or no tool edits that turn.
- Port conflicts: `start_vault_api.sh` picks next free port in 8790–8819 and writes `session-dev/run/vault_api.port`.
