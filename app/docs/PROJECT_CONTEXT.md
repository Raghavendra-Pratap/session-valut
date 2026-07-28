# Project Context — Session Vault

## Overview

**What it is:** Local-first Cursor session provenance: scrape and mirror chats into a vault, bind them to product slugs, and browse/bind via a Mapper UI with per-turn edits and context.

**Why it exists:** Cursor’s conversation store is opaque and not product-scoped. Folio/Mosaic (and other products) need reusable chat packs. Solving that binding problem produced a product: the **Session Vault Mapper**.

**Target user:** Raghav (multi-repo Cursor operator). Agents consume `by-product/<slug>/` packs.

## Stack

| Layer | Tech |
|-------|------|
| API + static host | Python 3 `ThreadingHTTPServer` (`scripts/vault_api.py`) |
| Mapper UI | Vite + React + TypeScript (`ui/`) |
| Data | JSON / JSONL under sibling `session-vault/` |
| Capture | `scrape_cursor.py`, hooks → inbox, `link_products.py` |
| Artifacts | `session_artifacts.py` (composerData + transcript) |

## Features (shipped)

| Feature | Status | Where |
|---------|--------|-------|
| Scrape Cursor DBs | done | `scripts/scrape_cursor.py` |
| Product link / by-product packs | done | `scripts/link_products.py` |
| Markdown export | done | `scripts/export_markdown.py` |
| Mapper Browse mode | done | `ui/src/App.tsx` |
| Mapper Bind mode | done | same |
| Per-turn Edits + Context | done | `session_artifacts.py` + ArtifactPanel |
| Colored unified diffs | done | `DiffBlock` in App.tsx |
| Hide projects column while reading | done | `.browse-read` CSS |
| Daemon API | done | `scripts/start_vault_api.sh` |
| Archive chats | done | assignments `archived_sessions` |

## User flows

### Browse a product chat

```
Open Mapper → select project → select chat → projects column hides
→ read You/Cursor thread → open Edits / Context on a turn → Close or Show projects
```

### Bind chats to a product

```
Toggle Bind → select sessions × products → link → Relink packs
```

### Refresh vault from Cursor

```
python3 scripts/scrape_cursor.py
python3 scripts/link_products.py
```

## Hard boundaries

1. **Data never enters product remotes** (Folio, Mosaic, etc.).
2. **Code lives in session-dev**; product truth in `product-dev/projects/session-vault/`.
3. Cursor UI restore is **not** a goal.

## Related docs

- [CODEBASE_MAP.md](./CODEBASE_MAP.md) — file map
- [EXPAND.md](./EXPAND.md) — how to add features safely
- [STUDIO_BRIDGE.md](./STUDIO_BRIDGE.md) — product-dev wiring
- Packet: `product/ (this bundle)`
