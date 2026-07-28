#!/usr/bin/env python3
"""
Map Cursor code edits + context/refs per user↔assistant exchange.

Primary: composer bubbles grouped into exchanges (user message → model response).
Fallback: vault transcript.jsonl, then markdown.
"""

from __future__ import annotations

import difflib
import json
import re
import sqlite3
from pathlib import Path

HOME = Path.home()
GDB = HOME / "Library/Application Support/Cursor/User/globalStorage/state.vscdb"

EDIT_TOOLS = {
    "edit_file_v2": "edit",
    "edit_file": "edit",
    "delete_file": "delete",
    "delete_file_v2": "delete",
}
READ_TOOLS = {
    "read_file_v2": "read",
    "read_file": "read",
    "ripgrep_raw_search": "search",
    "grep": "search",
    "glob_file_search": "search",
    "list_dir": "search",
    "list_dir_v2": "search",
    "semantic_search_full": "search",
}
JSONL_EDIT = {
    "Write": "write",
    "StrReplace": "edit",
    "Delete": "delete",
    "EditNotebook": "notebook",
    "ApplyPatch": "patch",
}
JSONL_READ = {"Read": "read", "Grep": "search", "Glob": "search"}

IMAGE_FILES_BLOCK = re.compile(
    r"<image_files>\s*(.*?)</image_files>",
    re.DOTALL | re.IGNORECASE,
)
IMAGE_PATH_LINE = re.compile(r"^\s*\d+\.\s+(\S.+)$", re.MULTILINE)
AT_REF = re.compile(r"@((?:[\w./\-]+(?:\s+[\w.&/\-]+)*))")
USER_QUERY = re.compile(
    r"<user_query>\s*(.*?)\s*</user_query>",
    re.DOTALL | re.IGNORECASE,
)


def short_path(p: str) -> str:
    s = (p or "").strip()
    if not s:
        return s
    if s.startswith("file://"):
        s = s[7:]
    s = s.replace("%20", " ").replace("%26", "&")
    home = str(Path.home())
    if s.startswith(home):
        s = "~" + s[len(home) :]
    return s


def _norm_path(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    p = raw.strip().strip("`").strip()
    if p.startswith("file://"):
        p = p[7:]
    p = p.replace("%20", " ").replace("%26", "&")
    if not p or p in {".", "/", "~"}:
        return None
    return p[:500]


def _uri_path(uri) -> str | None:
    if isinstance(uri, dict):
        return _norm_path(uri.get("path") or uri.get("external") or uri.get("fsPath"))
    if isinstance(uri, str):
        return _norm_path(uri)
    return None


def _parse_params(params):
    if isinstance(params, dict):
        return params
    if isinstance(params, str) and params.strip():
        try:
            return json.loads(params)
        except json.JSONDecodeError:
            return {}
    return {}


def _ro_db() -> sqlite3.Connection | None:
    if not GDB.exists():
        return None
    return sqlite3.connect(f"file:{GDB}?mode=ro", uri=True)


def _bump(
    bucket: dict,
    path: str,
    *,
    action: str | None = None,
    kind: str | None = None,
    meta: dict | None = None,
):
    cur = bucket.get(path)
    if not cur:
        cur = {
            "path": path,
            "short": short_path(path),
            "count": 0,
            "actions": [],
            "kinds": [],
        }
        if meta:
            cur.update(meta)
        bucket[path] = cur
    cur["count"] += 1
    if action and action not in cur["actions"]:
        cur["actions"].append(action)
    if kind and kind not in cur["kinds"]:
        cur["kinds"].append(kind)
    if meta:
        for k, v in meta.items():
            if k not in cur or cur[k] in (None, "", [], False):
                cur[k] = v


def _images_from_text(text: str) -> list[str]:
    out = []
    for block in IMAGE_FILES_BLOCK.finditer(text or ""):
        for m in IMAGE_PATH_LINE.finditer(block.group(1)):
            p = _norm_path(m.group(1))
            if p:
                out.append(p)
    return out


def _clean_user_text(text: str) -> str:
    if not text:
        return ""
    m = USER_QUERY.search(text)
    if m:
        return m.group(1).strip()
    # strip image_files blocks for display (listed under Shared)
    t = IMAGE_FILES_BLOCK.sub("", text)
    t = re.sub(r"\[Image\]\s*", "", t, flags=re.IGNORECASE)
    return t.strip()


def _finalize_items(bucket: dict, *, fileish_only: bool = False) -> list[dict]:
    items = []
    for item in bucket.values():
        kinds = set(item.get("kinds") or [])
        name = Path(item["path"]).name
        is_file = "." in name and not name.startswith(".")
        if fileish_only and not (
            is_file or (kinds & {"mention", "attached", "doc", "photo", "folder"})
        ):
            continue
        items.append(item)
    return sorted(items, key=lambda x: (-x["count"], x["short"]))


def _empty_exchange(idx: int) -> dict:
    return {
        "id": idx,
        "userText": "",
        "assistantText": "",
        "changes": {},
        "context": {},
        "shared": {},
        "edits": [],  # chronological edit events with diffs
    }


def _seal_exchange(ex: dict) -> dict:
    changes = _finalize_items(ex["changes"])
    context = _finalize_items(ex["context"], fileish_only=True)
    shared = _finalize_items(ex["shared"])
    edits = ex.get("edits") or []
    return {
        "id": ex["id"],
        "userText": (ex.get("userText") or "").strip(),
        "assistantText": (ex.get("assistantText") or "").strip(),
        "changes": changes,
        "edits": edits,
        "editCount": len(edits),
        "context": context,
        "shared": shared,
        "changeCount": len(changes),
        "contextCount": len(context),
        "sharedCount": len(shared),
        "refCount": len(shared) + len(context),
    }


def _load_composer_content(cur: sqlite3.Cursor, content_id: str | None) -> str | None:
    if not content_id:
        return None
    key = content_id if content_id.startswith("composer.content.") else f"composer.content.{content_id}"
    row = cur.execute(
        "SELECT value FROM cursorDiskKV WHERE key=?",
        (key,),
    ).fetchone()
    if not row:
        return None
    v = row[0]
    if isinstance(v, bytes):
        try:
            v = v.decode("utf-8", "replace")
        except Exception:
            return None
    if not isinstance(v, str):
        return None
    return v


def _make_diff(before: str | None, after: str | None, path: str, max_lines: int = 120) -> str | None:
    if after is None and before is None:
        return None
    b = (before or "").splitlines(keepends=True)
    a = (after or "").splitlines(keepends=True)
    if before is None:
        # create — show as added file (cap)
        lines = [f"--- /dev/null\n", f"+++ {short_path(path)}\n"]
        for i, line in enumerate(a[:max_lines]):
            lines.append("+" + (line if line.endswith("\n") else line + "\n"))
        if len(a) > max_lines:
            lines.append(f"+… ({len(a) - max_lines} more lines)\n")
        return "".join(lines)
    if after is None:
        lines = [f"--- {short_path(path)}\n", f"+++ /dev/null\n"]
        for i, line in enumerate(b[:max_lines]):
            lines.append("-" + (line if line.endswith("\n") else line + "\n"))
        if len(b) > max_lines:
            lines.append(f"-… ({len(b) - max_lines} more lines)\n")
        return "".join(lines)

    diff = list(
        difflib.unified_diff(
            b,
            a,
            fromfile=f"a/{short_path(path)}",
            tofile=f"b/{short_path(path)}",
            n=2,
        )
    )
    if not diff:
        return None
    if len(diff) > max_lines:
        head = diff[:max_lines]
        head.append(f"… ({len(diff) - max_lines} more diff lines)\n")
        return "".join(head)
    return "".join(diff)


def _ingest_user_context(ex: dict, bubble: dict, text: str):
    for p in _images_from_text(text):
        _bump(ex["shared"], p, kind="photo")
    for img in bubble.get("images") or []:
        p = None
        if isinstance(img, dict):
            src = img.get("source")
            p = _norm_path(
                img.get("path")
                or img.get("uri")
                or img.get("localPath")
                or (src.get("path") if isinstance(src, dict) else None)
            )
        else:
            p = _norm_path(str(img))
        if p:
            _bump(ex["shared"], p, kind="photo")

    ctx = bubble.get("context") if isinstance(bubble.get("context"), dict) else {}
    for sel in ctx.get("fileSelections") or []:
        p = _uri_path(sel.get("uri") if isinstance(sel, dict) else sel)
        if p:
            _bump(ex["context"], p, kind="attached")
    for sel in ctx.get("selectedDocs") or []:
        p = _uri_path(sel.get("uri") if isinstance(sel, dict) else sel) or _norm_path(
            str(sel.get("title") or sel.get("name") or "")
        )
        if p:
            _bump(ex["context"], p, kind="doc")
    for sel in ctx.get("selectedImages") or []:
        p = _uri_path(sel.get("uri") if isinstance(sel, dict) else sel)
        if p:
            _bump(ex["shared"], p, kind="photo")
    for sel in ctx.get("folderSelections") or []:
        p = _uri_path(sel.get("uri") if isinstance(sel, dict) else sel)
        if p:
            _bump(ex["context"], p, kind="folder")
    for m in AT_REF.finditer(text or ""):
        p = _norm_path(m.group(1))
        if p:
            _bump(ex["context"], p, kind="mention")


def _ingest_tool(ex: dict, tfd: dict, cur: sqlite3.Cursor | None = None):
    name = tfd.get("name") or ""
    status = (tfd.get("status") or "").lower()
    params = _parse_params(tfd.get("params"))
    result = tfd.get("result")
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            result = {}
    if not isinstance(result, dict):
        result = {}

    if name in EDIT_TOOLS:
        p = _norm_path(
            params.get("relativeWorkspacePath")
            or params.get("path")
            or params.get("targetFile")
            or params.get("filePath")
        )
        if p:
            action = EDIT_TOOLS[name]
            meta = {
                "status": status
                if status and status not in ("completed", "success", "")
                else "completed"
            }
            _bump(ex["changes"], p, action=action, meta=meta)

            before = None
            after = None
            if cur is not None:
                before = _load_composer_content(cur, result.get("beforeContentId"))
                after = _load_composer_content(cur, result.get("afterContentId"))
            stream = params.get("streamingContent")
            if after is None and isinstance(stream, str) and stream:
                after = stream
            if before is None and after is not None and not result.get("beforeContentId"):
                action_label = "create" if action != "delete" else action
            else:
                action_label = action

            diff = _make_diff(before, after, p)
            preview = None
            if not diff and isinstance(stream, str) and stream.strip():
                preview = stream.strip()[:400]
                if len(stream) > 400:
                    preview += "…"

            added = removed = None
            if diff:
                added = sum(
                    1
                    for line in diff.splitlines()
                    if line.startswith("+") and not line.startswith("+++")
                )
                removed = sum(
                    1
                    for line in diff.splitlines()
                    if line.startswith("-") and not line.startswith("---")
                )

            ex.setdefault("edits", []).append(
                {
                    "path": p,
                    "short": short_path(p),
                    "action": action_label,
                    "status": meta["status"],
                    "diff": diff,
                    "preview": preview,
                    "linesAdded": added,
                    "linesRemoved": removed,
                }
            )
            return "edit"
    if name in READ_TOOLS:
        p = _norm_path(
            params.get("targetFile")
            or params.get("effectiveUri")
            or params.get("path")
            or params.get("relativeWorkspacePath")
        )
        if p:
            _bump(ex["context"], p, kind=READ_TOOLS[name])
            return "read"
    return None


def extract_exchanges_from_composer(
    composer_id: str, max_bubbles: int = 8000
) -> dict | None:
    con = _ro_db()
    if not con:
        return None
    cur = con.cursor()
    row = cur.execute(
        "SELECT value FROM cursorDiskKV WHERE key=?",
        (f"composerData:{composer_id}",),
    ).fetchone()
    if not row:
        con.close()
        return None
    raw = row[0]
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", "replace")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        con.close()
        return None

    headers = data.get("fullConversationHeadersOnly") or []
    exchanges_raw: list[dict] = []
    current: dict | None = None
    tool_edits = 0
    tool_reads = 0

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

        role = bubble.get("type")
        text = bubble.get("text") or ""

        if role == 1:  # user → start new exchange
            if current is not None:
                exchanges_raw.append(current)
            current = _empty_exchange(len(exchanges_raw))
            cleaned = _clean_user_text(text)
            if cleaned:
                current["userText"] = (
                    (current["userText"] + "\n\n" + cleaned).strip()
                    if current["userText"]
                    else cleaned
                )
            _ingest_user_context(current, bubble, text)
            continue

        # assistant / tool bubbles
        if current is None:
            current = _empty_exchange(len(exchanges_raw))
        if text.strip():
            current["assistantText"] = (
                (current["assistantText"] + "\n\n" + text.strip()).strip()
                if current["assistantText"]
                else text.strip()
            )

        tfd = bubble.get("toolFormerData")
        if isinstance(tfd, dict) and tfd.get("name"):
            kind = _ingest_tool(current, tfd, cur)
            if kind == "edit":
                tool_edits += 1
            elif kind == "read":
                tool_reads += 1

    if current is not None:
        exchanges_raw.append(current)
    con.close()

    exchanges = [_seal_exchange(ex) for ex in exchanges_raw]
    # drop empty shells
    exchanges = [
        ex
        for ex in exchanges
        if ex["userText"]
        or ex["assistantText"]
        or ex["changeCount"]
        or ex["refCount"]
    ]
    for i, ex in enumerate(exchanges):
        ex["id"] = i

    return _aggregate(exchanges, "composer", data, tool_edits, tool_reads)


def extract_exchanges_from_jsonl(jsonl_path: Path) -> dict:
    try:
        lines = jsonl_path.read_text(errors="replace").splitlines()
    except OSError:
        return _aggregate([], "jsonl-error")

    exchanges_raw: list[dict] = []
    current: dict | None = None

    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        role = row.get("role")
        msg = row.get("message") or {}
        content = msg.get("content") if isinstance(msg, dict) else None
        if not isinstance(content, list):
            continue

        if role == "user":
            if current is not None:
                exchanges_raw.append(current)
            current = _empty_exchange(len(exchanges_raw))
            texts = []
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text":
                    text = block.get("text") or ""
                    for p in _images_from_text(text):
                        _bump(current["shared"], p, kind="photo")
                    for m in AT_REF.finditer(text):
                        p = _norm_path(m.group(1))
                        if p:
                            _bump(current["context"], p, kind="mention")
                    cleaned = _clean_user_text(text)
                    if cleaned:
                        texts.append(cleaned)
                elif block.get("type") in ("image", "file", "document"):
                    src = block.get("path") or block.get("filename") or block.get("name")
                    if isinstance(src, dict):
                        src = src.get("path") or src.get("url")
                    p = _norm_path(str(src) if src else None)
                    if p:
                        _bump(current["shared"], p, kind="attachment")
            current["userText"] = "\n\n".join(texts).strip()
            continue

        if role != "assistant":
            continue
        if current is None:
            current = _empty_exchange(len(exchanges_raw))
        texts = []
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text":
                t = (block.get("text") or "").strip()
                if t:
                    texts.append(t)
            elif block.get("type") == "tool_use":
                name = block.get("name") or ""
                inp = block.get("input") or {}
                if name in JSONL_EDIT:
                    p = _norm_path(inp.get("path") or inp.get("target_notebook"))
                    if p:
                        action = JSONL_EDIT[name]
                        _bump(current["changes"], p, action=action)
                        diff = None
                        preview = None
                        if name == "Write":
                            contents = inp.get("contents")
                            if isinstance(contents, str):
                                diff = _make_diff(None, contents, p)
                        elif name == "StrReplace":
                            old = inp.get("old_string") or ""
                            new = inp.get("new_string") or ""
                            if old or new:
                                # local hunk as pseudo-diff
                                hunk = [
                                    f"--- a/{short_path(p)}\n",
                                    f"+++ b/{short_path(p)}\n",
                                    "@@\n",
                                ]
                                for line in str(old).splitlines()[:40]:
                                    hunk.append(f"-{line}\n")
                                for line in str(new).splitlines()[:40]:
                                    hunk.append(f"+{line}\n")
                                diff = "".join(hunk)
                        elif name == "Delete":
                            diff = f"--- {short_path(p)}\n+++ /dev/null\n"
                        current.setdefault("edits", []).append(
                            {
                                "path": p,
                                "short": short_path(p),
                                "action": action,
                                "status": "completed",
                                "diff": diff,
                                "preview": preview,
                                "linesAdded": None,
                                "linesRemoved": None,
                            }
                        )
                elif name in JSONL_READ:
                    p = _norm_path(
                        inp.get("path")
                        or inp.get("target_directory")
                        or inp.get("file_path")
                    )
                    if p and Path(p).suffix:
                        _bump(current["context"], p, kind=JSONL_READ[name])
        if texts:
            chunk = "\n\n".join(texts)
            current["assistantText"] = (
                (current["assistantText"] + "\n\n" + chunk).strip()
                if current["assistantText"]
                else chunk
            )

    if current is not None:
        exchanges_raw.append(current)
    exchanges = [_seal_exchange(ex) for ex in exchanges_raw]
    exchanges = [
        ex
        for ex in exchanges
        if ex["userText"]
        or ex["assistantText"]
        or ex["changeCount"]
        or ex["refCount"]
    ]
    for i, ex in enumerate(exchanges):
        ex["id"] = i
    return _aggregate(exchanges, "jsonl")


def _aggregate(
    exchanges: list[dict],
    source: str,
    composer_data: dict | None = None,
    tool_edits: int = 0,
    tool_reads: int = 0,
) -> dict:
    changes: dict[str, dict] = {}
    context: dict[str, dict] = {}
    shared: dict[str, dict] = {}
    for ex in exchanges:
        for item in ex.get("changes") or []:
            _bump(
                changes,
                item["path"],
                action=(item.get("actions") or [None])[0],
                meta={"created": item.get("created")},
            )
            changes[item["path"]]["count"] = max(
                changes[item["path"]]["count"], item.get("count", 1)
            )
            for a in item.get("actions") or []:
                if a not in changes[item["path"]]["actions"]:
                    changes[item["path"]]["actions"].append(a)
        for item in ex.get("context") or []:
            _bump(context, item["path"], kind=(item.get("kinds") or [None])[0])
            context[item["path"]]["count"] = max(
                context[item["path"]]["count"], item.get("count", 1)
            )
            for k in item.get("kinds") or []:
                if k not in context[item["path"]]["kinds"]:
                    context[item["path"]]["kinds"].append(k)
        for item in ex.get("shared") or []:
            _bump(shared, item["path"], kind=(item.get("kinds") or [None])[0])
            shared[item["path"]]["count"] = max(
                shared[item["path"]]["count"], item.get("count", 1)
            )

    change_list = _finalize_items(changes)
    context_list = _finalize_items(context, fileish_only=True)
    shared_list = _finalize_items(shared)
    refs = list(shared_list) + [r for r in context_list if r["path"] not in shared]

    stats = {
        "toolEdits": tool_edits,
        "toolReads": tool_reads,
        "exchangeCount": len(exchanges),
    }
    if composer_data:
        stats["linesAdded"] = composer_data.get("totalLinesAdded")
        stats["linesRemoved"] = composer_data.get("totalLinesRemoved")
        stats["filesChangedCount"] = composer_data.get("filesChangedCount")

    return {
        "exchanges": exchanges,
        "changes": change_list,
        "refs": refs,
        "context": context_list,
        "shared": shared_list,
        "source": source,
        "changeCount": len(change_list),
        "refCount": len(refs),
        "contextCount": len(context_list),
        "sharedCount": len(shared_list),
        "stats": stats,
    }


def _merge_shared_into_exchanges(composer_pack: dict, vault_pack: dict) -> dict:
    """Attach vault photo paths onto exchanges by order of user messages with images."""
    vault_ex = vault_pack.get("exchanges") or []
    if not vault_ex:
        # flatten shared onto matching exchanges by shared-bearing vault turns
        return composer_pack

    comp_ex = composer_pack.get("exchanges") or []
    # Map vault exchanges that have shared → composer exchanges by index among
    # exchanges that have userText
    vi = 0
    for ce in comp_ex:
        # find next vault exchange with same-ish user content or just sequential
        while vi < len(vault_ex) and not (
            vault_ex[vi].get("shared") or vault_ex[vi].get("userText")
        ):
            vi += 1
        if vi >= len(vault_ex):
            break
        ve = vault_ex[vi]
        if ve.get("shared"):
            shared_map = {s["path"]: dict(s) for s in ce.get("shared") or []}
            for s in ve["shared"]:
                if s["path"] not in shared_map:
                    shared_map[s["path"]] = dict(s)
            shared_list = _finalize_items(shared_map)
            ce["shared"] = shared_list
            ce["sharedCount"] = len(shared_list)
            ce["refCount"] = ce.get("contextCount", 0) + ce["sharedCount"]
        vi += 1

    # refresh aggregates
    return _aggregate(
        comp_ex,
        "composer+vault",
        None,
        (composer_pack.get("stats") or {}).get("toolEdits", 0),
        (composer_pack.get("stats") or {}).get("toolReads", 0),
    )


def extract_session_artifacts(
    composer_id: str,
    sess_dir: Path | None = None,
    markdown: str = "",
) -> dict:
    from_composer = extract_exchanges_from_composer(composer_id)
    from_vault = None
    if sess_dir:
        jsonl = sess_dir / "transcript.jsonl"
        if jsonl.exists():
            from_vault = extract_exchanges_from_jsonl(jsonl)

    if from_composer and from_composer.get("exchanges"):
        if from_vault and (
            from_vault.get("sharedCount")
            or any(ex.get("shared") for ex in from_vault.get("exchanges") or [])
        ):
            return _merge_shared_into_exchanges(from_composer, from_vault)
        return from_composer

    if from_vault and from_vault.get("exchanges"):
        return from_vault

    # last resort: single exchange from markdown turns is not worth it
    return _aggregate([], "none")
