# Session Vault

Local-first **Cursor session provenance**: scrape chats into a vault, bind them to product slugs, browse with per-turn edits/context. Continuous updates via Cursor hooks + optional scheduled scrape.

**Data stays on your machine.** Never commit vault transcripts to public remotes.

## Requirements

- Cursor
- Python 3.10+
- Node.js 20+ (Mapper UI)

## Quick start (new clone)

```bash
git clone <this-repo> session-vault-app
cd session-vault-app

# Optional: put data somewhere specific (default ~/session-vault)
export SESSION_VAULT="$HOME/session-vault"

bash scripts/setup.sh
```

Then ingest + open the Mapper:

```bash
export SESSION_VAULT="$HOME/session-vault"   # if not already in your shell
python3 scripts/scrape_cursor.py --all
python3 scripts/link_products.py
bash scripts/start_vault_api.sh
# → http://127.0.0.1:8790/  (or port in run/vault_api.port)
```

In the Mapper:

- **Scan Cursor** — pick Developer / external volumes / all workspaces, then scrape
- **Browse / Bind** — map chats to products
- **Manage** — rename, aliases, archive, delete (packs kept on disk)

## Continuous updates

Two layers:

| Layer | What | Command |
|-------|------|---------|
| Live mirror | Turn events → `SESSION_VAULT/inbox/` | `bash scripts/install_hooks.sh user` then reload Cursor |
| Full catalog | Hourly scrape + link into Mapper | `bash scripts/install_scrape_schedule.sh` (macOS LaunchAgent; prints cron on Linux) |

Or both during setup:

```bash
bash scripts/setup.sh --hooks --schedule
```

Export vault path in your shell profile so hooks see it:

```bash
export SESSION_VAULT="$HOME/session-vault"
# or: source ~/.cursor/session-vault.env   # written by install_hooks.sh
```

## Environment

See [`.env.example`](./.env.example).

| Variable | Purpose |
|----------|---------|
| `SESSION_VAULT` | Data directory (default `~/session-vault`, or sibling `../session-vault`) |
| `SESSION_SCAN_ROOTS` | Limit scrape to these folders/drives |
| `CURSOR_USER_DIR` | Override Cursor Application Support / config path |

## Layout

```
session-dev/          # this repo (code)
  scripts/            # scrape, link, API, setup
  ui/                 # Mapper (Vite + React)
session-vault/        # YOUR data (created by setup; not in git)
  meta/               # product-map, assignments
  by-workspace/       # scraped chats
  by-product/         # packs per slug
  inbox/              # continuous hook events
```

## Safety

- Vault JSON/markdown can contain secrets from chats — treat as private
- Hooks and scrape never push to product remotes
- Delete in Mapper removes map bindings; `by-product/` files stay unless you delete them yourself

## Studio / multi-repo operators

If you use the Developer studios monorepo, product truth lives in `product-dev/projects/session-vault/`. See `docs/STUDIO_BRIDGE.md` and `AGENTS.md`. Cloners only need this README.

## Docs for agents

- [`docs/EXPAND.md`](./docs/EXPAND.md) — add features safely  
- [`docs/CODEBASE_MAP.md`](./docs/CODEBASE_MAP.md) — file map  
- [`docs/PROJECT_CONTEXT.md`](./docs/PROJECT_CONTEXT.md) — product context  
