# Session Vault

**Local-first Cursor session provenance.** Scrape chats into a private vault on your machine, bind them to product slugs, and browse transcripts with per-turn edits and context. Optional continuous capture via Cursor hooks and scheduled scrape.

> **This GitHub repo is code only.** Your chats, assignments, and inbox events live under `SESSION_VAULT` (default `~/session-vault`) and must never be committed. See [PRIVACY.md](./PRIVACY.md).

## Features

- Discover Cursor installs and workspaces (including external drives)
- Scrape composers + transcripts into a local vault
- Mapper UI: Browse / Bind, dark mode, project manage (rename, archive, delete)
- Per-exchange edits & context (from Cursor tool bubbles when available)
- Continuous: user hooks → inbox; optional hourly scrape + link

## Requirements

- [Cursor](https://cursor.com)
- Python 3.10+
- Node.js 20+

## Quick start

```bash
git clone https://github.com/Raghavendra-Pratap/session-valut.git
cd session-valut

export SESSION_VAULT="$HOME/session-vault"
bash app/scripts/setup.sh

python3 app/scripts/scrape_cursor.py --all
python3 app/scripts/link_products.py
bash app/scripts/start_vault_api.sh
# → http://127.0.0.1:8790/  (see app/run/vault_api.port)
```

Cloned layout is `app/scripts` + `app/ui`. Do not commit `$SESSION_VAULT`.

### Continuous updates

```bash
bash app/scripts/install_hooks.sh user          # live events → $SESSION_VAULT/inbox
bash app/scripts/install_scrape_schedule.sh     # hourly full scrape (macOS; cron hint on Linux)
```

Or: `bash app/scripts/setup.sh --hooks --schedule`

## Environment

| Variable | Purpose |
|----------|---------|
| `SESSION_VAULT` | Data directory (default `~/session-vault`) |
| `SESSION_SCAN_ROOTS` | Limit scrape to these folders/drives |
| `CURSOR_USER_DIR` | Override Cursor user data path |

Copy `.env.example` → `.env` if you like; exporting in the shell is enough.

## Layout (export bundle)

```
session-vault/          # this repository
  README.md
  PRIVACY.md
  app/
    scripts/            # scrape, link, API, setup
    ui/                 # Mapper (Vite + React)
    docs/               # architecture notes
  contracts/            # OpenAPI sketch
  product/              # product packet (scope / roadmap)
```

Your **data** directory (not in this repo):

```
~/session-vault/
  meta/                 # product-map, assignments
  by-workspace/         # scraped sessions
  by-product/           # packs per slug
  inbox/                # hook events
  checkpoints/          # optional patches
```

## Safety checklist before `git push`

- [ ] No `session-vault/` data folder in the commit
- [ ] No `.env` with machine-specific secrets
- [ ] No `inbox/`, `by-workspace/`, or `by-product/` trees
- [ ] `git status` shows only code, docs, contracts

## License

Add a license of your choice before publishing widely. Until then, treat as source-available for personal use.
