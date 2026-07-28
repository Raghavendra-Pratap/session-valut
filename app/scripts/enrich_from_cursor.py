#!/usr/bin/env python3
"""Fill missing conversation.md from Cursor composerData/bubbles/FTS."""

from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import cursor_blobs  # noqa: E402
import cursor_paths  # noqa: E402

VAULT = cursor_paths.vault_root()


def is_stub(md: str) -> bool:
    return (
        "No local agent-transcripts jsonl found" in md
        or not md.strip()
        or ("## user" not in md.lower() and "## assistant" not in md.lower())
    )


def enrich(limit: int | None = None) -> dict:
    by_ws = VAULT / "by-workspace"
    stats = {
        "checked": 0,
        "enriched": 0,
        "still_empty": 0,
        "skipped_has_body": 0,
        "sources": {},
    }
    for ws_dir in sorted(by_ws.iterdir()):
        idx = ws_dir / "index.json"
        if not idx.exists():
            continue
        index = json.loads(idx.read_text())
        changed = False
        for sess in index.get("sessions") or []:
            if sess.get("isSubagent"):
                continue
            cid = sess["composerId"]
            sess_dir = ws_dir / "sessions" / cid
            md_path = sess_dir / "conversation.md"
            if not sess_dir.exists():
                continue
            md = md_path.read_text() if md_path.exists() else ""
            stats["checked"] += 1
            if not is_stub(md):
                stats["skipped_has_body"] += 1
                continue
            if limit is not None and stats["enriched"] >= limit:
                continue
            extracted = cursor_blobs.extract_turns(cid)
            src = extracted["source"]
            stats["sources"][src] = stats["sources"].get(src, 0) + 1
            if src == "none" or not extracted["turns"]:
                stats["still_empty"] += 1
                # clearer stub
                name = extracted.get("name") or sess.get("name") or "(untitled)"
                stub = (
                    f"# {name}\n\n"
                    f"- composerId: `{cid}`\n"
                    f"- workspace: `{index.get('path')}`\n\n"
                    "_Empty in Cursor local store too — untitled draft or "
                    "conversation blobs were never written / already missing._\n"
                )
                md_path.write_text(stub)
                sess["hasCursorBody"] = False
                sess["bodySource"] = "none"
                changed = True
                continue
            name = extracted.get("name") or sess.get("name")
            new_md = cursor_blobs.turns_to_markdown(
                cid, name, extracted["turns"], src
            )
            md_path.write_text(new_md)
            # mark as having body for catalog
            sess["transcript"] = sess.get("transcript") or f"cursor:{src}"
            sess["bodySource"] = src
            sess["hasCursorBody"] = True
            if name and name != "(untitled)":
                sess["name"] = name
            stats["enriched"] += 1
            changed = True
            print(f"+ {cid[:8]}…  {src}  turns={extracted['text_turns']}  {name}")
        if changed:
            idx.write_text(json.dumps(index, indent=2) + "\n")
    report = VAULT / "meta" / "enrich-report.json"
    report.write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps(stats, indent=2))
    return stats


if __name__ == "__main__":
    enrich()
