# PRODUCT — session-vault

## Outcome

**Session Vault** makes Cursor chats durable, searchable, and product-bound — independent of Cursor’s conversation UI. You scrape/mirror sessions into a local vault, bind chats to products, and browse transcripts with per-turn **Edits** and **Context** so past work can be reused across Folio, Mosaic, and other products.

## Users

- Primary: **Raghav** — personal operator of many Cursor projects who needs chat provenance and product-scoped reuse
- Secondary: future agents/studios that consume `session-vault/by-product/<slug>/` packs

## Problem

Cursor chats are trapped in local DB blobs. Binding history to products was ad-hoc; transcripts lacked edit/context grounding. Solving “tag chats to Folio/Mosaic” grew into a full Mapper product with browse/bind modes, artifact diffs, and a local API.

## In scope (near-term)

- **Scrape** Cursor global/workspace stores → `session-vault/`
- **Mirror** ongoing hooks → vault inbox
- **Link** chats/workspaces ↔ product slugs (`assignments.json` + `product-map.json`)
- **Mapper UI** (Browse + Bind): projects → chats → transcript; many↔many bind; archive; per-exchange edits/context/diffs
- **Export** markdown packs per product for reuse
- Local-only HTTP API serving built UI (`vault_api.py`)

## Out of scope (for now)

- Restoring chats inside Cursor’s UI
- Cloud sync / multi-user SaaS
- Auto-committing vault or checkpoints into product git remotes
- Shipping as a public consumer app

## Acceptance (product-level)

- [x] Scrape produces `by-workspace/` indexes + transcripts
- [x] Mapper Browse: project → chat list → readable transcript
- [x] Bind: link/unlink sessions ↔ products; relink `by-product/`
- [x] Per-turn Edits (unified diffs) + Context from Cursor tool bubbles
- [x] Archive irrelevant/empty chats without deleting Cursor data
- [ ] Documented expansion path so a cold agent can extend without rediscovering architecture
- [ ] Optional packaged export under `product-dev/exports/session-vault/` (code only; no vault data)

## Implementation home (locked)

| Path | Owns |
|------|------|
| `session-dev (this app/)` | **Main implementation** (scripts + Mapper UI) |
| `$SESSION_VAULT (local data)` | **Data only** (never product remotes) |
| `product/ (this bundle)` | Product truth, contracts, roadmap, ADRs |

Deep recovery: `session-dev/docs/` (`PROJECT_CONTEXT.md`, `CODEBASE_MAP.md`, `EXPAND.md`, `STUDIO_BRIDGE.md`).

## Sibling products

Session Vault **feeds** Folio / Mosaic / others via `by-product/<slug>/`. It is not a MOSAIC block itself — it is studio infrastructure that became a first-class product.

## Links

- ROADMAP.md · WORKSTREAMS.md · STATUS.md · STUDIOS.md · EXPORT.md · contracts/ · decisions/
- Repo docs: `session-dev (this app/)/docs/`
