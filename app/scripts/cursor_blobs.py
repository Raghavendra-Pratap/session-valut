#!/usr/bin/env python3
"""Read conversation text from Cursor local DBs (composerData + bubbles + FTS)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

HOME = Path.home()
GDB = HOME / "Library/Application Support/Cursor/User/globalStorage/state.vscdb"
CDB = HOME / "Library/Application Support/Cursor/User/globalStorage/conversation-search.db"

# bubble type: 1 = user, 2 = assistant (and tool/thinking variants with empty text)
ROLE = {1: "user", 2: "assistant"}


def _ro(path: Path) -> sqlite3.Connection | None:
    if not path.exists():
        return None
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def extract_turns(composer_id: str, max_bubbles: int = 4000) -> dict:
    """
    Returns {
      source: composerData|fts|none,
      name, turns: [{role,text}],
      bubble_count, text_turns
    }
    """
    out = {
        "source": "none",
        "name": None,
        "turns": [],
        "bubble_count": 0,
        "text_turns": 0,
    }
    con = _ro(GDB)
    if not con:
        return out
    cur = con.cursor()
    row = cur.execute(
        "SELECT value FROM cursorDiskKV WHERE key=?",
        (f"composerData:{composer_id}",),
    ).fetchone()
    if row:
        raw = row[0]
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        data = json.loads(raw)
        out["name"] = data.get("name")
        headers = data.get("fullConversationHeadersOnly") or []
        out["bubble_count"] = len(headers)
        turns = []
        for h in headers[:max_bubbles]:
            bid = h.get("bubbleId")
            if not bid:
                continue
            brow = cur.execute(
                "SELECT value FROM cursorDiskKV WHERE key=?",
                (f"bubbleId:{composer_id}:{bid}",),
            ).fetchone()
            if not brow:
                continue
            bv = brow[0]
            if isinstance(bv, bytes):
                bv = bv.decode("utf-8", "replace")
            try:
                bubble = json.loads(bv)
            except json.JSONDecodeError:
                continue
            text = (bubble.get("text") or "").strip()
            if not text:
                continue
            role = ROLE.get(bubble.get("type"), "assistant")
            turns.append({"role": role, "text": text})
        out["turns"] = turns
        out["text_turns"] = len(turns)
        if turns:
            out["source"] = "composerData"
            con.close()
            return out
        con.close()

    # FTS fallback (flattened search body — less structured)
    ccon = _ro(CDB)
    if ccon:
        cc = ccon.cursor()
        r = cc.execute(
            "SELECT fts_rowid, title FROM conversations WHERE id=?",
            (composer_id,),
        ).fetchone()
        if r:
            out["name"] = out["name"] or r[1]
            body = cc.execute(
                "SELECT c1 FROM conversation_fts_content WHERE id=?",
                (r[0],),
            ).fetchone()
            if body and body[0] and body[0].strip():
                out["turns"] = [{"role": "note", "text": body[0].strip()}]
                out["text_turns"] = 1
                out["source"] = "fts"
        ccon.close()
    return out


def turns_to_markdown(composer_id: str, name: str | None, turns: list[dict], source: str) -> str:
    title = name or "(untitled)"
    lines = [
        f"# {title}",
        "",
        f"- composerId: `{composer_id}`",
        f"- source: `{source}` (Cursor local store)",
        "",
        "---",
        "",
    ]
    for t in turns:
        lines.append(f"## {t['role']}")
        lines.append("")
        lines.append(t["text"])
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys

    cid = sys.argv[1] if len(sys.argv) > 1 else ""
    if not cid:
        raise SystemExit("usage: cursor_blobs.py <composerId>")
    r = extract_turns(cid)
    print(json.dumps({k: r[k] for k in r if k != "turns"}, indent=2))
    print("first turns:", r["turns"][:2])
