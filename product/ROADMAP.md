# ROADMAP — session-vault

Ordered vertical slices (not “frontend then backend”).

## Now

1. Product packet + recovery docs locked (this export)
2. Keep Mapper stable: browse layout, colored diffs, daemon start script

## Next

1. Persist browse selection (project + chat) across reload
2. Faster session detail (lazy-load diffs / cache artifact parse)
3. Search across transcripts within a product
4. “Export this chat / product pack” from Mapper UI

## Later

1. Optional SQLite catalog index over vault JSON
2. Agent-facing MCP or CLI for “chats for product X”
3. Redaction pipeline before any external share
4. Packaged desktop wrapper (only if personal loop demands it)

## Done

- Scrape + link + markdown export scripts
- Mapper UI Browse / Bind
- Per-exchange edits + context + unified diffs
- Unbind that materializes workspace inheritance
- Daemon start (`start_vault_api.sh`)
- Product packet + `session-dev/docs/` expansion kit
