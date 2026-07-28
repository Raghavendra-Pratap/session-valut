# STUDIOS — session-vault

Which specialist studios are connected to this project packet.

| Studio | Path | Role on this project |
|--------|------|----------------------|
| session-dev | `session-dev (this app/)` | **Main implementation** — scrape, mirror, API, Mapper UI |
| frontend-dev | `frontend-dev` | Optional visual craft / brief notes only (UI source of truth is session-dev `ui/`) |
| backend-dev | `backend-dev` | — (API lives in session-dev Python) |
| qa-dev | `qa-dev` | Contract smoke when SV-008 opens |
| security-dev | `security-dev` | Redaction / secret scan before any share |
| content-dev | `content-dev` | — |
| data-dev | `data-dev` | — |
| devops-dev | `devops-dev` | — |

## Target repos

| Path | Owns |
|------|------|
| `session-dev (this app/)` | Code (scripts + `ui/`) |
| `$SESSION_VAULT (local data)` | Data (assignments, transcripts, by-product packs) — **not** pushed with product remotes |
| `product/ (this bundle)` | Product truth, contracts, roadmap |

## Conflict order

1. This packet (`PRODUCT` / contracts / ADRs)
2. `session-dev/docs/` + `AGENTS.md`
3. Studio skills under `session-dev/.cursor/skills/`
