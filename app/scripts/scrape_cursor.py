#!/usr/bin/env python3
"""Backfill Cursor chats/agents into session-vault (outside product repos)."""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import cursor_paths  # noqa: E402

VAULT = cursor_paths.ensure_vault()


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def safe_name(s: str, max_len: int = 80) -> str:
    s = re.sub(r"[^\w\-.]+", "-", s.strip(), flags=re.UNICODE)
    s = re.sub(r"-+", "-", s).strip("-")
    return (s or "untitled")[:max_len]


def find_transcript(composer_id: str, projects: Path) -> Path | None:
    if not projects.is_dir():
        return None
    matches = list(projects.glob(f"**/agent-transcripts/{composer_id}/{composer_id}.jsonl"))
    if matches:
        return matches[0]
    matches = list(projects.glob(f"**/agent-transcripts/**/{composer_id}.jsonl"))
    if matches:
        return matches[0]
    matches = list(projects.glob(f"**/agent-transcripts/**/subagents/{composer_id}.jsonl"))
    if matches:
        return matches[0]
    return None


def jsonl_to_markdown(jsonl_path: Path) -> str:
    lines_out = []
    try:
        with jsonl_path.open() as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                role = obj.get("role") or "unknown"
                msg = obj.get("message") or obj
                text = ""
                content = msg.get("content") if isinstance(msg, dict) else None
                if isinstance(content, list):
                    parts = []
                    for c in content:
                        if isinstance(c, dict) and c.get("type") == "text":
                            parts.append(c.get("text") or "")
                        elif isinstance(c, str):
                            parts.append(c)
                    text = "\n".join(parts)
                elif isinstance(content, str):
                    text = content
                elif isinstance(msg, dict) and "text" in msg:
                    text = str(msg.get("text") or "")
                else:
                    text = json.dumps(msg, ensure_ascii=False)[:2000]
                if len(text) > 50000:
                    text = text[:50000] + "\n\n…[truncated]"
                lines_out.append(f"## {role}\n\n{text}\n")
    except OSError as e:
        return f"_Failed to read transcript: {e}_\n"
    return "\n".join(lines_out) if lines_out else "_Empty transcript_\n"


def scrape(
    roots: list[Path] | None = None,
    *,
    all_workspaces: bool = False,
) -> dict:
    """
    Scrape Cursor composers into the vault.

    roots: only include workspaces whose folder path is under these roots/drives.
    all_workspaces: ignore roots filter (scrape every workspace Cursor knows).
    """
    paths = cursor_paths.cursor_paths()
    gdb = paths["global_db"]
    projects = paths["projects"] or Path.home() / ".cursor" / "projects"
    ws_store = paths["workspace_storage"]

    if not gdb or not Path(gdb).exists():
        raise SystemExit(
            "Missing Cursor global DB. Set CURSOR_USER_DIR or install Cursor.\n"
            f"Looked at: {cursor_paths.candidate_cursor_user_dirs()}"
        )

    VAULT.mkdir(parents=True, exist_ok=True)
    (VAULT / "by-workspace").mkdir(exist_ok=True)
    (VAULT / "meta").mkdir(exist_ok=True)

    if roots is None and not all_workspaces:
        roots = cursor_paths.default_scan_roots()
        # If no common project folders exist, scrape everything Cursor knows
        if not roots:
            all_workspaces = True
            roots = []

    ws_map = cursor_paths.load_workspace_map(ws_store)
    con = sqlite3.connect(str(gdb))
    cur = con.cursor()

    report = {
        "scraped_at": utc_now(),
        "cursor_user_dir": str(paths["user_dir"]) if paths["user_dir"] else None,
        "roots": [str(r) for r in (roots or [])],
        "all_workspaces": all_workspaces,
        "workspaces": [],
        "totals": {
            "workspaces": 0,
            "composers": 0,
            "with_transcript": 0,
            "without_transcript": 0,
            "copied_jsonl_bytes": 0,
            "skipped_outside_roots": 0,
        },
    }

    ids = [
        r[0]
        for r in cur.execute(
            "SELECT DISTINCT workspaceId FROM composerHeaders WHERE workspaceId IS NOT NULL"
        )
    ]

    for wsid in ids:
        info = ws_map.get(wsid, {"path": "(unknown)", "type": "unknown", "storage": ""})
        path = info.get("path") or ""
        if not all_workspaces and roots:
            if not cursor_paths.path_under_roots(path, roots):
                report["totals"]["skipped_outside_roots"] += 1
                continue

        rows = cur.execute(
            """
            SELECT composerId, createdAt, lastUpdatedAt, isArchived, isSubagent, value
            FROM composerHeaders WHERE workspaceId=?
            """,
            (wsid,),
        ).fetchall()
        if not rows:
            continue

        ws_dir = VAULT / "by-workspace" / wsid
        sessions_dir = ws_dir / "sessions"
        sessions_dir.mkdir(parents=True, exist_ok=True)

        index = {
            "workspaceId": wsid,
            "path": path,
            "type": info.get("type"),
            "scraped_at": utc_now(),
            "sessions": [],
        }

        with_t = without_t = 0
        for cid, created, updated, archived, sub, value in rows:
            try:
                meta = json.loads(value) if value else {}
            except json.JSONDecodeError:
                meta = {}
            name = meta.get("name") or "(untitled)"
            entry = {
                "composerId": cid,
                "name": name,
                "createdAt": created,
                "lastUpdatedAt": updated,
                "isArchived": bool(archived),
                "isSubagent": bool(sub),
                "unifiedMode": meta.get("unifiedMode"),
                "totalLinesAdded": meta.get("totalLinesAdded"),
                "totalLinesRemoved": meta.get("totalLinesRemoved"),
                "transcript": None,
                "markdown": None,
            }

            tpath = find_transcript(cid, Path(projects))
            sess_dir = sessions_dir / cid
            sess_dir.mkdir(exist_ok=True)
            (sess_dir / "header.json").write_text(
                json.dumps({**entry, "rawHeader": meta}, indent=2, default=str) + "\n"
            )

            if tpath and tpath.exists():
                with_t += 1
                dest = sess_dir / "transcript.jsonl"
                shutil.copy2(tpath, dest)
                report["totals"]["copied_jsonl_bytes"] += dest.stat().st_size
                md = jsonl_to_markdown(tpath)
                md_path = sess_dir / "conversation.md"
                title = (
                    f"# {name}\n\n"
                    f"- composerId: `{cid}`\n"
                    f"- workspace: `{path}`\n"
                    f"- scraped: {utc_now()}\n\n---\n\n"
                )
                md_path.write_text(title + md)
                entry["transcript"] = str(dest.relative_to(VAULT))
                entry["markdown"] = str(md_path.relative_to(VAULT))
            else:
                without_t += 1
                stub = (
                    f"# {name}\n\n"
                    f"- composerId: `{cid}`\n"
                    f"- workspace: `{path}`\n"
                    f"- scraped: {utc_now()}\n\n"
                    "_No local agent-transcripts jsonl found. "
                    "Title/metadata only — body may live only in Cursor blobs._\n"
                )
                (sess_dir / "conversation.md").write_text(stub)
                entry["markdown"] = str((sess_dir / "conversation.md").relative_to(VAULT))

            index["sessions"].append(entry)

        (ws_dir / "index.json").write_text(json.dumps(index, indent=2) + "\n")
        report["workspaces"].append(
            {
                "workspaceId": wsid,
                "path": path,
                "composers": len(rows),
                "with_transcript": with_t,
                "without_transcript": without_t,
            }
        )
        report["totals"]["workspaces"] += 1
        report["totals"]["composers"] += len(rows)
        report["totals"]["with_transcript"] += with_t
        report["totals"]["without_transcript"] += without_t
        print(
            f"OK {wsid[:8]}…  {len(rows):3} composers  +tx={with_t}  -tx={without_t}  {path[-60:]}"
        )

    con.close()
    report_path = VAULT / "meta" / "scrape-report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    print("\nWrote", report_path)
    print("Totals:", json.dumps(report["totals"], indent=2))
    return report


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--all",
        action="store_true",
        help="Include every Cursor workspace (ignore root filters)",
    )
    ap.add_argument(
        "--root",
        action="append",
        default=[],
        help="Only workspaces under this drive/folder (repeatable). "
        "Also SESSION_SCAN_ROOTS.",
    )
    ap.add_argument(
        "--discover",
        action="store_true",
        help="Print Cursor + workspace discovery JSON and exit (no scrape)",
    )
    ap.add_argument(
        "--walk",
        action="store_true",
        help="With --discover: also walk first root for .cursor / .code-workspace",
    )
    args = ap.parse_args()
    roots = cursor_paths.parse_roots(args.root) if args.root else None
    if args.discover:
        print(
            json.dumps(
                cursor_paths.discover(roots or cursor_paths.parse_roots(None), walk=args.walk),
                indent=2,
            )
        )
        raise SystemExit(0)
    scrape(roots=roots, all_workspaces=args.all)
