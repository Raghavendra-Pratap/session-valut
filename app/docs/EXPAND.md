# Expand Session Vault — agent playbook

Use this when adding features so you do not rediscover architecture.

## Before coding

1. Read packet: `product-dev/projects/session-vault/PRODUCT.md` + `WORKSTREAMS.md`
2. Read [PROJECT_CONTEXT.md](./PROJECT_CONTEXT.md) + [CODEBASE_MAP.md](./CODEBASE_MAP.md)
3. Add/adjust a WORKSTREAMS row (`SV-xxx`) and STATUS “Now”
4. If API shape changes → update `projects/session-vault/contracts/openapi.yaml`

## Where to change what

| Goal | Touch |
|------|--------|
| New API route | `scripts/vault_api.py` + openapi |
| Richer artifacts / diffs | `scripts/session_artifacts.py` + Reader/ArtifactPanel |
| Bind / assignment rules | `scripts/link_products.py` (+ ADR if semantics change) |
| Browse/Bind UX | `ui/src/App.tsx`, `styles.css` |
| Scrape coverage | `scripts/scrape_cursor.py`, `cursor_blobs.py` |
| Visual craft only | Prefer editing `session-dev/ui` directly (not frontend-dev brief fork) |

## Build & run

```bash
export SESSION_VAULT="${SESSION_VAULT:-$HOME/session-vault}"
bash /path/to/session-dev/scripts/setup.sh          # first clone
bash /path/to/session-dev/scripts/start_vault_api.sh
# open http://127.0.0.1:$(cat run/vault_api.port)/
```

Hot reload (optional): `cd ui && npm run dev` (proxies `/api`).

Continuous (new users):

```bash
bash scripts/install_hooks.sh user
bash scripts/install_scrape_schedule.sh
```

## Data safety checklist

- [ ] No writes into Folio/Mosaic/Recall git remotes
- [ ] No committing `session-vault/` transcripts or assignments to public remotes
- [ ] Redact secrets if exporting markdown externally
- [ ] Unlink must keep explicit empty lists when unbinding inherited products (see link_products)

## After shipping a slice

1. Mark WORKSTREAMS row `done`
2. Update STATUS.md date + Next
3. One-line note in ROADMAP Done if user-visible
4. Optional: `bash product-dev/scripts/export-session-vault.sh`

## Do not

- Invent a second OpenAPI in briefs that competes with the packet
- Move UI source of truth to `frontend-dev/briefs/session-vault`
- Treat Cursor UI restore as in-scope
