# ADR-002 — Per-exchange artifacts from Cursor composerData

Status: Accepted  
Date: 2026-07-28

## Context

Chat-level “files touched” was too coarse. Users need edits and context for each user↔assistant exchange.

## Decision

1. Parse Cursor `composerData` bubbles (`toolFormerData`: `edit_file_v2`, `read_file_v2`, …) via `session_artifacts.py`.
2. Align with vault `transcript.jsonl` for user photos (`<image_files>`).
3. Session API returns `exchanges[]` with `edits` (unified diffs from before/after), `context`, `shared`, `changes`.
4. Mapper shows Edits / Context controls between You and Cursor bubbles for that turn only.

## Consequences

- Diffs require local Cursor DB blobs; vault-only installs may lack rich edit payloads.
- Artifact parse cost is on session detail load — cache/lazy later (SV-006/roadmap).
