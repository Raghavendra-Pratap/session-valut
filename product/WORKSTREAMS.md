# WORKSTREAMS — session-vault

Parallel tasks against `contracts/`. **Implement in** `session-dev (this app/)` (UI under `ui/`, API/scripts under `scripts/`). Vault data stays in `$SESSION_VAULT (local data)`.

| ID | Stream | Studio | Contract ref | Status | Notes |
|----|--------|--------|--------------|--------|-------|
| SV-001-be | Catalog + assignments API | session-dev | openapi `/api/catalog` | done | `vault_api.py` + `link_products.py` |
| SV-001-fe | Browse: projects → chats → reader | session-dev | same | done | Hide projects col while reading |
| SV-002-be | Session detail + exchanges/artifacts | session-dev | `/api/session/{id}` | done | `session_artifacts.py` |
| SV-002-fe | Edits / Context panels + colored diffs | session-dev | same | done | DiffBlock green/red |
| SV-003-be | Link / unlink / archive / relink | session-dev | PUT assignments, POST relink | done | Materialized unbind |
| SV-003-fe | Bind mode UI | session-dev | same | done | Toggle Browse ↔ Bind |
| SV-004-docs | Product packet + expansion docs | product-dev + session-dev | PRODUCT + docs/ | done | This stream |
| SV-005-fe | Persist browse selection | session-dev | — | todo | localStorage |
| SV-006-be | Transcript search within product | session-dev | new path TBD | todo | |
| SV-007-fe | Export pack from Mapper | session-dev | export_markdown | todo | |
| SV-008-qa | Contract smoke: health + catalog + session | qa-dev | openapi + examples | todo | |
| SV-009-be | Product manage API (PATCH/DELETE/archive) | session-dev | `/api/products/{slug}` | done | rename, aliases, notes, archive; delete keeps packs |
| SV-009-fe | Manage drawer on selected project | session-dev | same | done | Folio Manage panel |
| SV-010-be | Auto-discover Cursor + workspaces by drive/root | session-dev | `/api/discover`, `/api/scrape` | done | `cursor_paths.py`; SESSION_SCAN_ROOTS |
| SV-010-fe | Scan Cursor panel in Mapper | session-dev | same | done | Find + scrape under roots |
| SV-011 | Clone-ready setup (portable paths, hooks, schedule) | session-dev | README + setup.sh | done | SESSION_VAULT; install_hooks user; LaunchAgent |

## Status legend

- `todo` — ready
- `active` — in progress
- `blocked` — waiting on ADR
- `done` — landed in session-dev

## Soft deps

- Scrape must have run before Mapper shows rich catalogs
- Diffs require Cursor `composerData` blobs still on disk
- Never write vault contents into Folio/Mosaic remotes
