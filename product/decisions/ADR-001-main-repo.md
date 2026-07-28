# ADR-001 — Main implementation repo is session-dev

Status: Accepted  
Date: 2026-07-28

## Context

Session provenance started as studio craft (`session-dev`) to support Folio/Mosaic. The Mapper UI + API became a product. Duplicating sources into frontend/backend briefs would fork truth. Vault JSON must stay out of product remotes.

## Decision

1. **Main repo** for all Session Vault code: `session-dev (this app/)` (`scripts/`, `ui/`, hooks, skills).
2. **Data root**: `$SESSION_VAULT (local data)` — sibling folder; not committed to Folio/Mosaic/Session Vault remotes.
3. **Product packet** `product-dev/projects/session-vault/` owns PRODUCT, ROADMAP, WORKSTREAMS, contracts, ADRs.
4. Specialist briefs (if any) hold craft notes only — no competing OpenAPI or app source of truth.
5. Deep recovery docs live in `session-dev/docs/`.

## Consequences

- Agents implement in session-dev; update packet STATUS/WORKSTREAMS when slices move.
- `export-project.sh` alone is insufficient (expects BE/FE briefs); use `export-session-vault.sh` for optional bundles.
- ACTIVE default remains mosaic unless the user switches; session-vault is a parallel packet.
