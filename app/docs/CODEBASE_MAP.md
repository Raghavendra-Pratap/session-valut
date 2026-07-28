# Codebase map — session-dev

```
session-dev/
├── AGENTS.md                 # Agent entry + conflict order
├── PRODUCT.md                # Studio note → points at product packet
├── README.md                 # Human quick start
├── docs/                     # Recovery / expansion (you are here)
├── scripts/
│   ├── vault_api.py          # HTTP API + serves ui/dist
│   ├── start_vault_api.sh    # Daemon; writes run/vault_api.port
│   ├── session_artifacts.py  # Per-exchange edits/context/diffs
│   ├── link_products.py      # assignments + by-product relink
│   ├── scrape_cursor.py      # Backfill from Cursor stores
│   ├── cursor_blobs.py       # Read composerData / blobs
│   ├── enrich_from_cursor.py
│   ├── export_markdown.py
│   ├── checkpoint_patch.py
│   └── install_hooks.sh
├── ui/
│   ├── src/App.tsx           # Browse + Bind + Reader + DiffBlock
│   ├── src/ChatProse.tsx     # Lightweight markdown in bubbles
│   ├── src/api.ts            # Fetch wrappers
│   ├── src/styles.css        # Reading-room visual system
│   └── dist/                 # Built assets (API serves these)
├── .cursor/skills/           # scrape, mirror, reuse, session-router
└── run/                      # pid/port (gitignored ideally)
    logs/                     # vault_api.log

session-vault/                # SIBLING — data only
├── meta/
│   ├── assignments.json      # session_products, workspace_products, archived
│   ├── product-map.json
│   └── *-report.json
├── by-workspace/<wsid>/      # index.json + session folders
├── by-product/<slug>/        # Linked packs for products
├── inbox/                    # Mirror hook drops
└── checkpoints/              # Patches only — not product branches
```

## Key types (API)

- **Catalog** — sessions, workspaces, products, scraped_at
- **Session detail** — transcript, `exchanges[]` with edits/context/shared
- **Assignments** — many↔many maps; empty session list = explicit unbound

## UI modes

| Mode | Layout |
|------|--------|
| Browse | Projects \| Folio chats \| Transcript (projects hide when chat open) |
| Bind | Source tabs + product panel + multi-select link/unlink |

## Ports

Default **8790**; daemon may use 8790–8819. Always read `run/vault_api.port`.
