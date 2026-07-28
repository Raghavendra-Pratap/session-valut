# Privacy & data safety

Session Vault is **local-first**. This repository contains **application code only**. Your Cursor chats never belong in git.

## What stays on your machine

| Location | Contents | Git? |
|----------|----------|------|
| `SESSION_VAULT` (default `~/session-vault`) | Transcripts, assignments, product packs, inbox events, checkpoints | **Never commit** |
| Cursor Application Support / config | Composer DBs, workspace storage | Cursor-owned; Session Vault only reads |
| This repo | Scripts, Mapper UI, docs, contracts | Safe to publish |

## What this project does *not* do

- Upload chats to a cloud Session Vault service
- Push vault contents into Folio / Mosaic / other product remotes
- Restore conversations inside Cursor’s UI
- Ship sample transcripts or assignment dumps in the repo

## Continuous mirror

User hooks write **event excerpts** under `$SESSION_VAULT/inbox/`. Treat that folder as sensitive (same as chat logs). Scheduled scrape copies fuller session material into `$SESSION_VAULT/by-workspace/` — also local-only.

## Before you share anything

If you export markdown packs (`by-product/<slug>/`) or paste Mapper content elsewhere:

1. Redact API keys, tokens, `.env` values, and private URLs
2. Prefer product-scoped packs over dumping the whole vault
3. Do not zip `meta/assignments.json` + transcripts for public gists

## Reporting

If you find a path in this repo that embeds personal vault data or absolute home directories that should be generic, open an issue or PR.
