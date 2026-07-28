#!/usr/bin/env python3
"""Local API + static UI host for Session Vault mapper."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SCRIPTS = Path(__file__).resolve().parent
SESSION = SCRIPTS.parent
UI_DIST = SESSION / "ui" / "dist"
UI_SRC = SESSION / "ui"

sys.path.insert(0, str(SCRIPTS))
import cursor_blobs  # noqa: E402
import cursor_paths  # noqa: E402
import link_products  # noqa: E402
import scrape_cursor  # noqa: E402
import session_artifacts  # noqa: E402

VAULT = cursor_paths.ensure_vault()


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_catalog() -> dict:
    assignments = link_products.load_assignments()
    product_map = link_products.load_map()
    sessions = []
    workspaces = []

    by_ws = VAULT / "by-workspace"
    if by_ws.is_dir():
        for ws_dir in sorted(by_ws.iterdir()):
            idx = ws_dir / "index.json"
            if not idx.exists():
                continue
            index = json.loads(idx.read_text())
            wsid = index.get("workspaceId") or ws_dir.name
            path = index.get("path") or ""
            parents = [s for s in (index.get("sessions") or []) if not s.get("isSubagent")]
            subs = [s for s in (index.get("sessions") or []) if s.get("isSubagent")]
            workspaces.append(
                {
                    "workspaceId": wsid,
                    "path": path,
                    "type": index.get("type"),
                    "parentCount": len(parents),
                    "subagentCount": len(subs),
                    "products": list(
                        (assignments.get("workspace_products") or {}).get(wsid) or []
                    ),
                }
            )
            for sess in parents:
                cid = sess["composerId"]
                slugs, source = link_products.resolve_products(
                    cid, wsid, sess.get("name") or "", assignments, product_map
                )
                arch = (assignments.get("archived_sessions") or {}).get(cid)
                sessions.append(
                    {
                        "composerId": cid,
                        "name": sess.get("name") or "(untitled)",
                        "workspaceId": wsid,
                        "workspacePath": path,
                        "hasTranscript": bool(sess.get("transcript")),
                        "isArchived": bool(sess.get("isArchived")),
                        "vaultArchived": bool(arch),
                        "archiveMeta": arch,
                        "products": slugs,
                        "linkSource": source,
                        "assignedProducts": list(
                            (assignments.get("session_products") or {}).get(cid) or []
                        ),
                    }
                )

    products = []
    for slug, cfg in sorted(product_map.items()):
        if not isinstance(cfg, dict):
            cfg = {"aliases": [slug], "notes": ""}
        products.append(
            {
                "slug": slug,
                "aliases": cfg.get("aliases") or [slug],
                "notes": cfg.get("notes") or "",
                "archived": bool(cfg.get("archived")),
                "archived_at": cfg.get("archived_at"),
            }
        )

    # include assignment-only products
    for slugs in (assignments.get("session_products") or {}).values():
        for s in slugs:
            if s not in product_map:
                products.append(
                    {
                        "slug": s,
                        "aliases": [s],
                        "notes": "",
                        "archived": False,
                        "archived_at": None,
                    }
                )
                product_map[s] = True
    for slugs in (assignments.get("workspace_products") or {}).values():
        for s in slugs:
            if s not in product_map:
                products.append(
                    {
                        "slug": s,
                        "aliases": [s],
                        "notes": "",
                        "archived": False,
                        "archived_at": None,
                    }
                )
                product_map[s] = True

    # dedupe products
    seen = set()
    uniq = []
    for p in products:
        if p["slug"] in seen:
            continue
        seen.add(p["slug"])
        uniq.append(p)

    active = [s for s in sessions if not s.get("vaultArchived")]
    archived = [s for s in sessions if s.get("vaultArchived")]

    return {
        "scraped_at": _scrape_time(),
        "assignments": assignments,
        "workspaces": workspaces,
        "sessions": sessions,
        "products": uniq,
        "stats": {
            "sessions": len(sessions),
            "workspaces": len(workspaces),
            "products": len(uniq),
            "unmatched": sum(1 for s in active if not s["products"]),
            "with_body": sum(1 for s in active if s["hasTranscript"]),
            "archived": len(archived),
            "active": len(active),
        },
    }


def _scrape_time() -> str | None:
    p = VAULT / "meta" / "scrape-report.json"
    if p.exists():
        try:
            return json.loads(p.read_text()).get("scraped_at")
        except Exception:
            return None
    return None


def find_session_dir(composer_id: str) -> Path | None:
    by_ws = VAULT / "by-workspace"
    if not by_ws.is_dir():
        return None
    for ws_dir in by_ws.iterdir():
        cand = ws_dir / "sessions" / composer_id
        if cand.is_dir():
            return cand
    return None


def session_workspace_meta(composer_id: str) -> tuple[str, str]:
    """Return (workspaceId, title) for a composer, or ('', '') if unknown."""
    sess_dir = find_session_dir(composer_id)
    if not sess_dir:
        return "", ""
    wsid = sess_dir.parent.parent.name
    title = ""
    hp = sess_dir / "header.json"
    if hp.exists():
        try:
            title = json.loads(hp.read_text()).get("name") or ""
        except Exception:
            title = ""
    if not title:
        idx = sess_dir.parent.parent / "index.json"
        if idx.exists():
            try:
                for sess in json.loads(idx.read_text()).get("sessions") or []:
                    if sess.get("composerId") == composer_id:
                        title = sess.get("name") or ""
                        break
            except Exception:
                pass
    return wsid, title


def parse_turns(markdown: str) -> list[dict]:
    """Split conversation.md into role turns (## user / ## assistant)."""
    turns: list[dict] = []
    current_role = None
    buf: list[str] = []
    for line in markdown.splitlines():
        if line.startswith("## ") and line[3:].strip().lower() in {
            "user",
            "assistant",
            "system",
            "tool",
            "unknown",
        }:
            if current_role is not None:
                turns.append({"role": current_role, "text": "\n".join(buf).strip()})
            current_role = line[3:].strip().lower()
            buf = []
        else:
            buf.append(line)
    if current_role is not None:
        turns.append({"role": current_role, "text": "\n".join(buf).strip()})
    return [t for t in turns if t["text"]]


def load_session(composer_id: str, max_chars: int = 120_000) -> dict | None:
    sess_dir = find_session_dir(composer_id)
    header: dict = {}
    if sess_dir:
        hp = sess_dir / "header.json"
        if hp.exists():
            try:
                header = json.loads(hp.read_text())
            except Exception:
                header = {}
    md_path = sess_dir / "conversation.md" if sess_dir else None
    markdown = md_path.read_text() if md_path and md_path.exists() else ""
    body_source = "vault"
    stubby = (
        "No local agent-transcripts jsonl found" in markdown
        or "Empty in Cursor local store" in markdown
        or (
            markdown
            and "## user" not in markdown.lower()
            and "## assistant" not in markdown.lower()
        )
        or not markdown.strip()
    )

    # Live enrich from Cursor DB when vault only has a stub
    if stubby:
        extracted = cursor_blobs.extract_turns(composer_id)
        if extracted["source"] != "none" and extracted["turns"]:
            name = extracted.get("name") or header.get("name")
            markdown = cursor_blobs.turns_to_markdown(
                composer_id, name, extracted["turns"], extracted["source"]
            )
            body_source = extracted["source"]
            # persist so next open is fast
            if sess_dir:
                sess_dir.mkdir(parents=True, exist_ok=True)
                (sess_dir / "conversation.md").write_text(markdown)
            header["name"] = name or header.get("name")
        else:
            name = (extracted.get("name") if extracted else None) or header.get(
                "name"
            ) or "(untitled)"
            markdown = (
                f"# {name}\n\n"
                f"- composerId: `{composer_id}`\n\n"
                "_No chat text found. This looks like an empty untitled draft in Cursor "
                "(no composerData / bubbles / search index) — not just a scrape miss._\n"
            )
            body_source = "none"
            if sess_dir:
                sess_dir.mkdir(parents=True, exist_ok=True)
                (sess_dir / "conversation.md").write_text(markdown)

    truncated = False
    if len(markdown) > max_chars:
        markdown = markdown[:max_chars] + "\n\n…[truncated for UI]"
        truncated = True
    turns = parse_turns(markdown)
    if not turns and markdown.strip():
        turns = [{"role": "note", "text": markdown.strip()}]
    wsid = None
    if sess_dir:
        try:
            wsid = sess_dir.parent.parent.name
        except Exception:
            pass
    has_body = body_source in ("composerData", "fts", "vault") and any(
        t.get("role") in ("user", "assistant") for t in turns
    )
    # vault jsonl path also counts
    if sess_dir and (sess_dir / "transcript.jsonl").exists():
        has_body = True
        if body_source == "vault" and not any(
            t.get("role") in ("user", "assistant") for t in turns
        ):
            pass
    assignments = link_products.load_assignments()
    arch = (assignments.get("archived_sessions") or {}).get(composer_id)
    artifacts = session_artifacts.extract_session_artifacts(
        composer_id, sess_dir, markdown
    )
    exchanges = artifacts.get("exchanges") or []
    # Prefer exchange-based transcript when we have real user/assistant text
    if exchanges and any(ex.get("userText") or ex.get("assistantText") for ex in exchanges):
        turns = []
        for ex in exchanges:
            if ex.get("userText"):
                turns.append(
                    {
                        "role": "user",
                        "text": ex["userText"],
                        "exchangeId": ex["id"],
                    }
                )
            if ex.get("assistantText"):
                turns.append(
                    {
                        "role": "assistant",
                        "text": ex["assistantText"],
                        "exchangeId": ex["id"],
                    }
                )
            elif ex.get("changeCount") or ex.get("refCount"):
                # tools-only response still needs a placeholder so UI can attach buttons
                turns.append(
                    {
                        "role": "assistant",
                        "text": "(tool activity — open Edits / Context)",
                        "exchangeId": ex["id"],
                    }
                )

    return {
        "composerId": composer_id,
        "workspaceId": wsid,
        "name": header.get("name") or "(untitled)",
        "hasTranscript": has_body
        or bool(header.get("transcript"))
        or bool(exchanges),
        "bodySource": body_source,
        "truncated": truncated,
        "markdown": markdown,
        "turns": turns,
        "exchanges": exchanges,
        "header": header,
        "vaultArchived": bool(arch),
        "archiveMeta": arch,
        "changes": artifacts.get("changes") or [],
        "refs": artifacts.get("refs") or [],
        "context": artifacts.get("context") or [],
        "shared": artifacts.get("shared") or [],
        "changeCount": artifacts.get("changeCount") or 0,
        "refCount": artifacts.get("refCount") or 0,
        "contextCount": artifacts.get("contextCount") or 0,
        "sharedCount": artifacts.get("sharedCount") or 0,
        "artifactsSource": artifacts.get("source"),
        "artifactStats": artifacts.get("stats") or {},
    }


def load_workspace_detail(workspace_id: str) -> dict | None:
    ws_dir = VAULT / "by-workspace" / workspace_id
    idx = ws_dir / "index.json"
    if not idx.exists():
        return None
    index = json.loads(idx.read_text())
    assignments = link_products.load_assignments()
    product_map = link_products.load_map()
    wsid = index.get("workspaceId") or workspace_id
    path = index.get("path") or ""
    sessions = []
    for sess in index.get("sessions") or []:
        if sess.get("isSubagent"):
            continue
        cid = sess["composerId"]
        slugs, source = link_products.resolve_products(
            cid, wsid, sess.get("name") or "", assignments, product_map
        )
        arch = (assignments.get("archived_sessions") or {}).get(cid)
        sessions.append(
            {
                "composerId": cid,
                "name": sess.get("name") or "(untitled)",
                "workspaceId": wsid,
                "workspacePath": path,
                "hasTranscript": bool(sess.get("transcript")),
                "isArchived": bool(sess.get("isArchived")),
                "vaultArchived": bool(arch),
                "archiveMeta": arch,
                "products": slugs,
                "linkSource": source,
                "assignedProducts": list(
                    (assignments.get("session_products") or {}).get(cid) or []
                ),
            }
        )
    return {
        "workspaceId": wsid,
        "path": path,
        "type": index.get("type"),
        "products": list((assignments.get("workspace_products") or {}).get(wsid) or []),
        "sessions": sessions,
    }


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        # Prefer built UI; fall back to ui/ for dev static open
        root = UI_DIST if (UI_DIST / "index.html").exists() else (UI_SRC if (UI_SRC / "index.html").exists() else SESSION)
        super().__init__(*args, directory=str(root), **kwargs)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _json(self, code: int, obj):
        body = json.dumps(obj, indent=2, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,PUT,POST,PATCH,DELETE,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        return json.loads(raw.decode() or "{}")

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,PUT,POST,PATCH,DELETE,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            paths = cursor_paths.cursor_paths()
            return self._json(
                200,
                {
                    "ok": True,
                    "vault": str(VAULT),
                    "cursor_found": paths["user_dir"] is not None,
                    "cursor_user_dir": str(paths["user_dir"]) if paths["user_dir"] else None,
                },
            )
        if parsed.path == "/api/discover":
            qs = parse_qs(parsed.query or "")
            root_vals = qs.get("root") or []
            walk = (qs.get("walk") or ["0"])[0] in ("1", "true", "yes")
            all_ws = (qs.get("all") or ["0"])[0] in ("1", "true", "yes")
            roots = (
                cursor_paths.parse_roots(root_vals)
                if root_vals
                else None  # → default_scan_roots inside discover()
            )
            return self._json(
                200,
                cursor_paths.discover(
                    roots, walk=walk, all_workspaces=all_ws
                ),
            )
        if parsed.path == "/api/catalog":
            return self._json(200, load_catalog())
        if parsed.path == "/api/assignments":
            return self._json(200, link_products.load_assignments())
        if parsed.path.startswith("/api/session/"):
            cid = parsed.path[len("/api/session/") :].strip("/")
            if not cid or "/" in cid:
                return self._json(400, {"error": "bad composer id"})
            detail = load_session(cid)
            if not detail:
                return self._json(404, {"error": "session not found in vault"})
            return self._json(200, detail)
        if parsed.path.startswith("/api/workspace/"):
            rest = parsed.path[len("/api/workspace/") :].strip("/")
            parts = rest.split("/")
            wsid = parts[0]
            if not wsid:
                return self._json(400, {"error": "bad workspace id"})
            detail = load_workspace_detail(wsid)
            if not detail:
                return self._json(404, {"error": "workspace not found"})
            return self._json(200, detail)
        return super().do_GET()

    def do_PUT(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/assignments":
            data = self._read_json()
            # Full replace or merge ops
            mode = data.get("mode") or "replace"
            current = link_products.load_assignments()
            if mode == "replace":
                current["session_products"] = data.get("session_products") or {}
                current["workspace_products"] = data.get("workspace_products") or {}
            elif mode == "link":
                # many-to-many link: sessions[] × products[] (union)
                # workspaces[] × products[] (union)
                sp = current.setdefault("session_products", {})
                wp = current.setdefault("workspace_products", {})
                products = data.get("products") or []
                for cid in data.get("sessions") or []:
                    cur = list(sp.get(cid) or [])
                    for p in products:
                        if p not in cur:
                            cur.append(p)
                    sp[cid] = cur
                for wsid in data.get("workspaces") or []:
                    cur = list(wp.get(wsid) or [])
                    for p in products:
                        if p not in cur:
                            cur.append(p)
                    wp[wsid] = cur
            elif mode == "unlink":
                sp = current.setdefault("session_products", {})
                wp = current.setdefault("workspace_products", {})
                products = set(data.get("products") or [])
                product_map = link_products.load_map()
                for cid in data.get("sessions") or []:
                    if not products:
                        # Clear explicit session assignment (may re-inherit workspace)
                        sp.pop(cid, None)
                    else:
                        # Materialize current resolved list so workspace/auto
                        # inheritance can be unbound at chat level.
                        cur = list(sp.get(cid) or [])
                        if cid not in sp:
                            wsid, title = session_workspace_meta(cid)
                            cur, _src = link_products.resolve_products(
                                cid, wsid, title, current, product_map
                            )
                        sp[cid] = [p for p in cur if p not in products]
                        # Keep empty list — explicit unbound (see resolve_products)
                for wsid in data.get("workspaces") or []:
                    if not products:
                        wp.pop(wsid, None)
                    else:
                        wp[wsid] = [p for p in (wp.get(wsid) or []) if p not in products]
                        if not wp[wsid]:
                            wp.pop(wsid, None)
            elif mode == "set_session":
                # replace products for one/many sessions
                sp = current.setdefault("session_products", {})
                products = data.get("products") or []
                for cid in data.get("sessions") or []:
                    if products:
                        sp[cid] = list(dict.fromkeys(products))
                    else:
                        sp.pop(cid, None)
            elif mode == "set_workspace":
                wp = current.setdefault("workspace_products", {})
                products = data.get("products") or []
                for wsid in data.get("workspaces") or []:
                    if products:
                        wp[wsid] = list(dict.fromkeys(products))
                    else:
                        wp.pop(wsid, None)
            elif mode == "archive":
                archived = current.setdefault("archived_sessions", {})
                reason = data.get("reason") or "irrelevant"
                note = data.get("note") or ""
                at = utc_now()
                for cid in data.get("sessions") or []:
                    archived[cid] = {
                        "reason": reason,
                        "note": note,
                        "archived_at": at,
                    }
            elif mode == "unarchive":
                archived = current.setdefault("archived_sessions", {})
                for cid in data.get("sessions") or []:
                    archived.pop(cid, None)
            else:
                return self._json(400, {"error": f"unknown mode {mode}"})

            current["version"] = 1
            current["updated_at"] = utc_now()
            link_products.save_assignments(current)
            relink = bool(data.get("relink", True))
            report = link_products.link() if relink else None
            return self._json(
                200,
                {"ok": True, "assignments": current, "link_report": report},
            )
        return self._json(404, {"error": "not found"})

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/products":
            data = self._read_json()
            slug = link_products.normalize_slug(data.get("slug") or "")
            if not slug:
                return self._json(400, {"error": "invalid slug"})
            pmap = link_products.load_map()
            if slug not in pmap:
                pmap[slug] = {
                    "aliases": data.get("aliases") or [slug],
                    "notes": data.get("notes") or "created via mapper UI",
                    "archived": False,
                }
                link_products.save_map(pmap)
            return self._json(200, {"ok": True, "slug": slug, "products": pmap})
        if parsed.path == "/api/relink":
            report = link_products.link()
            return self._json(200, {"ok": True, "report": report})
        if parsed.path == "/api/scrape":
            data = self._read_json()
            root_list = data.get("roots") or data.get("root") or []
            if isinstance(root_list, str):
                root_list = [root_list]
            roots = cursor_paths.parse_roots(root_list) if root_list else None
            all_ws = bool(data.get("all") or data.get("all_workspaces"))
            walk = bool(data.get("walk"))
            # Always return discovery first if requested
            if data.get("discover_only"):
                return self._json(
                    200,
                    {
                        "ok": True,
                        "discover": cursor_paths.discover(
                            roots or cursor_paths.parse_roots(None), walk=walk
                        ),
                    },
                )
            try:
                # Keep scrape writing into the same vault the API serves
                scrape_cursor.VAULT = VAULT
                report = scrape_cursor.scrape(roots=roots, all_workspaces=all_ws)
                # Relink packs after scrape so Mapper catalogs stay fresh
                link_report = None
                if data.get("relink", True):
                    link_report = link_products.link()
                return self._json(
                    200,
                    {
                        "ok": True,
                        "report": report,
                        "link_report": link_report,
                        "discover": cursor_paths.discover(
                            roots or cursor_paths.parse_roots(None),
                            walk=False,
                            all_workspaces=all_ws,
                        ),
                    },
                )
            except SystemExit as e:
                return self._json(400, {"error": str(e)})
            except Exception as e:
                return self._json(500, {"error": str(e)})
        return self._json(404, {"error": "not found"})

    def do_PATCH(self):
        parsed = urlparse(self.path)
        if not parsed.path.startswith("/api/products/"):
            return self._json(404, {"error": "not found"})
        slug = parsed.path[len("/api/products/") :].strip("/")
        if not slug or "/" in slug:
            return self._json(400, {"error": "bad product slug"})
        data = self._read_json()
        relink = bool(data.get("relink", True))
        try:
            result_slug = link_products.normalize_slug(slug)
            if "slug" in data and data.get("slug") is not None:
                renamed = link_products.rename_product(slug, data["slug"])
                result_slug = renamed["slug"]
            cfg = link_products.update_product(
                result_slug,
                aliases=data.get("aliases") if "aliases" in data else None,
                notes=data.get("notes") if "notes" in data else None,
                archived=data.get("archived") if "archived" in data else None,
                archived_at=utc_now() if data.get("archived") is True else None,
            )
            report = link_products.link() if relink else None
            return self._json(
                200,
                {
                    "ok": True,
                    "slug": result_slug,
                    "product": cfg,
                    "link_report": report,
                },
            )
        except ValueError as e:
            msg = str(e)
            code = 409 if "already exists" in msg else 400
            return self._json(code, {"error": msg})

    def do_DELETE(self):
        parsed = urlparse(self.path)
        if not parsed.path.startswith("/api/products/"):
            return self._json(404, {"error": "not found"})
        slug = parsed.path[len("/api/products/") :].strip("/")
        if not slug or "/" in slug:
            return self._json(400, {"error": "bad product slug"})
        # query: ?relink=0 to skip
        qs = parse_qs(parsed.query or "")
        relink = (qs.get("relink") or ["1"])[0] != "0"
        try:
            result = link_products.delete_product(slug, strip_assignments=True)
            report = link_products.link() if relink else None
            return self._json(
                200, {"ok": True, "deleted": result, "link_report": report}
            )
        except ValueError as e:
            return self._json(400, {"error": str(e)})


def daemonize(pidfile: Path, logfile: Path) -> None:
    """Detach from parent so Cursor/agent shells cannot reap the server."""
    pidfile.parent.mkdir(parents=True, exist_ok=True)
    logfile.parent.mkdir(parents=True, exist_ok=True)

    if os.fork() > 0:
        # parent waits briefly then exits; child continues
        raise SystemExit(0)
    os.setsid()
    if os.fork() > 0:
        raise SystemExit(0)

    sys.stdout.flush()
    sys.stderr.flush()
    with open(logfile, "a", encoding="utf-8") as log:
        os.dup2(log.fileno(), sys.stdout.fileno())
        os.dup2(log.fileno(), sys.stderr.fileno())
    with open("/dev/null", "rb") as devnull:
        os.dup2(devnull.fileno(), sys.stdin.fileno())
    pidfile.write_text(str(os.getpid()) + "\n")


def pick_free_port(start: int = 8790, end: int = 8819) -> int:
    import socket

    for port in range(start, end + 1):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", port))
            return port
        except OSError:
            continue
        finally:
            s.close()
    raise SystemExit(f"no free port in {start}-{end}")


def main():
    import argparse

    ap = argparse.ArgumentParser(description="Session Vault mapper API")
    ap.add_argument(
        "port",
        nargs="?",
        type=int,
        default=None,
        help="Port (default: first free from 8790)",
    )
    ap.add_argument(
        "--daemon",
        action="store_true",
        help="Detach and keep running after the shell exits",
    )
    ap.add_argument(
        "--pidfile",
        type=Path,
        default=SESSION / "run" / "vault_api.pid",
    )
    ap.add_argument(
        "--logfile",
        type=Path,
        default=SESSION / "logs" / "vault_api.log",
    )
    ap.add_argument(
        "--portfile",
        type=Path,
        default=SESSION / "run" / "vault_api.port",
    )
    args = ap.parse_args()

    port = args.port if args.port is not None else pick_free_port()

    if args.daemon:
        daemonize(args.pidfile, args.logfile)

    # Ensure assignments file exists
    if not link_products.ASSIGN_PATH.exists():
        link_products.save_assignments(link_products.load_assignments())

    args.portfile.parent.mkdir(parents=True, exist_ok=True)
    args.portfile.write_text(str(port) + "\n")
    if not args.daemon:
        args.pidfile.parent.mkdir(parents=True, exist_ok=True)
        args.pidfile.write_text(str(os.getpid()) + "\n")

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Session Vault Mapper  http://127.0.0.1:{port}/", flush=True)
    print(f"API catalog            http://127.0.0.1:{port}/api/catalog", flush=True)
    print(f"Vault                  {VAULT}", flush=True)
    if not (UI_DIST / "index.html").exists():
        print(
            "NOTE: UI not built yet — run: cd session-dev/ui && npm install && npm run build",
            flush=True,
        )
        print(
            "      Or open Vite dev with proxy (npm run dev) against this API.",
            flush=True,
        )
    try:
        server.serve_forever()
    finally:
        for p in (args.pidfile, args.portfile):
            try:
                if p.exists() and p.read_text().strip() in {
                    str(os.getpid()),
                    str(port),
                }:
                    p.unlink()
            except OSError:
                pass


if __name__ == "__main__":
    main()
