#!/usr/bin/env python3
"""Link scraped sessions into by-product/<slug>/ using assignments + product-map."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import cursor_paths  # noqa: E402

VAULT = cursor_paths.vault_root()
MAP_PATH = VAULT / "meta" / "product-map.json"
ASSIGN_PATH = VAULT / "meta" / "assignments.json"


def _refresh_paths() -> None:
    global VAULT, MAP_PATH, ASSIGN_PATH
    VAULT = cursor_paths.vault_root()
    MAP_PATH = VAULT / "meta" / "product-map.json"
    ASSIGN_PATH = VAULT / "meta" / "assignments.json"


def load_map() -> dict:
    _refresh_paths()
    if not MAP_PATH.exists():
        return {}
    return json.loads(MAP_PATH.read_text())


def save_map(data: dict) -> None:
    _refresh_paths()
    MAP_PATH.parent.mkdir(parents=True, exist_ok=True)
    MAP_PATH.write_text(json.dumps(data, indent=2) + "\n")


def normalize_slug(raw: str) -> str:
    slug = (raw or "").strip().lower().replace(" ", "-")
    slug = "".join(c for c in slug if c.isalnum() or c == "-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug.strip("-")


def rename_product(old_slug: str, new_slug: str) -> dict:
    """Rename product in map + assignments; move by-product folder if present."""
    _refresh_paths()
    old = normalize_slug(old_slug)
    new = normalize_slug(new_slug)
    if not old or not new:
        raise ValueError("invalid slug")
    if old == new:
        return {"slug": old, "renamed": False}
    pmap = load_map()
    if old not in pmap:
        # allow rename of assignment-only products by creating map entry
        pmap[old] = {"aliases": [old], "notes": ""}
    if new in pmap:
        raise ValueError(f"slug already exists: {new}")
    cfg = dict(pmap.pop(old))
    aliases = [a for a in (cfg.get("aliases") or []) if a != old]
    if new not in aliases:
        aliases = [new] + aliases
    cfg["aliases"] = list(dict.fromkeys(aliases))
    pmap[new] = cfg
    save_map(pmap)

    assignments = load_assignments()
    for bucket in ("session_products", "workspace_products"):
        mapping = assignments.setdefault(bucket, {})
        for key, slugs in list(mapping.items()):
            if old not in (slugs or []):
                continue
            mapping[key] = list(
                dict.fromkeys(new if s == old else s for s in (slugs or []))
            )
    save_assignments(assignments)

    old_dir = VAULT / "by-product" / old
    new_dir = VAULT / "by-product" / new
    if old_dir.exists() and not new_dir.exists():
        old_dir.rename(new_dir)

    return {"slug": new, "from": old, "renamed": True}


def update_product(
    slug: str,
    *,
    aliases: list[str] | None = None,
    notes: str | None = None,
    archived: bool | None = None,
    archived_at: str | None = None,
) -> dict:
    key = normalize_slug(slug)
    if not key:
        raise ValueError("invalid slug")
    pmap = load_map()
    cfg = dict(pmap.get(key) or {"aliases": [key], "notes": ""})
    if aliases is not None:
        cleaned = []
        for a in aliases:
            a = (a or "").strip()
            if a and a not in cleaned:
                cleaned.append(a)
        if key not in cleaned:
            cleaned.insert(0, key)
        cfg["aliases"] = cleaned
    if notes is not None:
        cfg["notes"] = notes
    if archived is not None:
        cfg["archived"] = bool(archived)
        if archived:
            cfg["archived_at"] = archived_at or cfg.get("archived_at")
        else:
            cfg.pop("archived_at", None)
    pmap[key] = cfg
    save_map(pmap)
    return {"slug": key, **cfg}


def delete_product(slug: str, *, strip_assignments: bool = True) -> dict:
    """Remove product from map (+ assignments). Keeps by-product/ files on disk."""
    _refresh_paths()
    key = normalize_slug(slug)
    if not key:
        raise ValueError("invalid slug")
    pmap = load_map()
    existed = key in pmap
    pmap.pop(key, None)
    save_map(pmap)

    stripped = 0
    if strip_assignments:
        assignments = load_assignments()
        for bucket in ("session_products", "workspace_products"):
            mapping = assignments.setdefault(bucket, {})
            for id_key, slugs in list(mapping.items()):
                if key not in (slugs or []):
                    continue
                mapping[id_key] = [s for s in (slugs or []) if s != key]
                stripped += 1
                if bucket == "workspace_products" and not mapping[id_key]:
                    mapping.pop(id_key, None)
        save_assignments(assignments)

    return {
        "slug": key,
        "removed_from_map": existed,
        "assignment_rows_touched": stripped,
        "kept_pack_dir": str(VAULT / "by-product" / key),
    }


def load_assignments() -> dict:
    """
    Schema:
    {
      "version": 1,
      "session_products": { "<composerId>": ["folio", "mosaic"] },
      "workspace_products": { "<workspaceId>": ["studios"] },
      "archived_sessions": {
        "<composerId>": { "reason": "empty|irrelevant|other", "note": "", "archived_at": "..." }
      },
      "updated_at": "..."
    }
    Many-to-many: one session → many products; one product ← many sessions.
    Workspace assignment applies to all parent sessions in that workspace (union).
    Archived sessions are hidden from default mapping and excluded from by-product packs.
    """
    _refresh_paths()
    if not ASSIGN_PATH.exists():
        return {
            "version": 1,
            "session_products": {},
            "workspace_products": {},
            "archived_sessions": {},
        }
    data = json.loads(ASSIGN_PATH.read_text())
    data.setdefault("session_products", {})
    data.setdefault("workspace_products", {})
    data.setdefault("archived_sessions", {})
    return data


def save_assignments(data: dict) -> None:
    _refresh_paths()
    ASSIGN_PATH.parent.mkdir(parents=True, exist_ok=True)
    ASSIGN_PATH.write_text(json.dumps(data, indent=2) + "\n")


def match_slug_auto(title: str, product_map: dict) -> list[str]:
    t = (title or "").lower()
    hits = []
    for slug, cfg in product_map.items():
        if cfg.get("archived"):
            continue
        aliases = cfg.get("aliases") or [slug]
        for a in aliases:
            if a.lower() in t:
                hits.append(slug)
                break
    return hits


def resolve_products(
    composer_id: str,
    workspace_id: str,
    title: str,
    assignments: dict,
    product_map: dict,
) -> tuple[list[str], str]:
    """Return (slugs, source) where source is assignment|workspace|auto|none."""
    sp = assignments.get("session_products") or {}
    wp = assignments.get("workspace_products") or {}
    # Presence of a session key wins — including [] for "explicitly unbound"
    # (so unbinding a workspace-inherited product does not fall back again).
    if composer_id in sp:
        return list(dict.fromkeys(sp[composer_id] or [])), "assignment"
    if workspace_id in wp and wp[workspace_id]:
        return list(dict.fromkeys(wp[workspace_id])), "workspace"
    auto = match_slug_auto(title, product_map)
    if auto:
        return auto, "auto"
    return [], "none"


def link() -> dict:
    _refresh_paths()
    cursor_paths.ensure_vault(VAULT)
    product_map = load_map()
    assignments = load_assignments()
    by_ws = VAULT / "by-workspace"
    by_prod = VAULT / "by-product"
    by_prod.mkdir(exist_ok=True)

    # Ensure all known product keys exist (map + assignments)
    all_slugs = set(product_map.keys())
    for slugs in (assignments.get("session_products") or {}).values():
        all_slugs.update(slugs)
    for slugs in (assignments.get("workspace_products") or {}).values():
        all_slugs.update(slugs)

    linked: dict[str, list] = {slug: [] for slug in sorted(all_slugs)}
    unmatched = []
    sources = {"assignment": 0, "workspace": 0, "auto": 0, "none": 0}

    for ws_dir in sorted(by_ws.iterdir()):
        if not ws_dir.is_dir():
            continue
        idx_path = ws_dir / "index.json"
        if not idx_path.exists():
            continue
        index = json.loads(idx_path.read_text())
        wsid = index.get("workspaceId") or ws_dir.name
        for sess in index.get("sessions") or []:
            if sess.get("isSubagent"):
                continue
            name = sess.get("name") or ""
            cid = sess["composerId"]
            # Skip vault-archived chats in product packs
            if cid in (assignments.get("archived_sessions") or {}):
                continue
            src = ws_dir / "sessions" / cid
            if not src.exists():
                continue
            slugs, source = resolve_products(cid, wsid, name, assignments, product_map)
            sources[source] = sources.get(source, 0) + 1
            item = {
                "composerId": cid,
                "name": name,
                "workspaceId": wsid,
                "workspacePath": index.get("path"),
                "hasTranscript": bool(sess.get("transcript")),
                "source": str(src.relative_to(VAULT)),
                "linkSource": source,
                "products": slugs,
            }
            if slugs:
                for slug in slugs:
                    linked.setdefault(slug, []).append(item)
            else:
                unmatched.append(item)

    report = {"linked": {}, "unmatched_count": len(unmatched), "sources": sources}

    for slug, items in linked.items():
        # ensure product exists in map
        if slug not in product_map:
            product_map[slug] = {"aliases": [slug], "notes": "created via mapper UI"}
        dest = by_prod / slug
        dest.mkdir(exist_ok=True)
        sessions_dir = dest / "sessions"
        if sessions_dir.exists():
            for p in list(sessions_dir.iterdir()):
                if p.is_symlink() or p.is_file():
                    p.unlink()
                elif p.is_dir():
                    shutil.rmtree(p)
        else:
            sessions_dir.mkdir()

        # clear flat md copies from previous runs (uuid.md)
        for p in dest.glob("*.md"):
            if p.name != "INDEX.md":
                p.unlink()

        lines = [
            f"# {slug}",
            "",
            f"Product pack for reuse. Sessions: **{len(items)}**",
            "",
            "| Chat | Body | Link | composerId |",
            "|------|------|------|------------|",
        ]
        # dedupe by composerId (same session can appear once)
        seen = set()
        unique_items = []
        for it in items:
            if it["composerId"] in seen:
                continue
            seen.add(it["composerId"])
            unique_items.append(it)

        for it in sorted(unique_items, key=lambda x: x["name"]):
            src = VAULT / it["source"]
            link_path = sessions_dir / it["composerId"]
            try:
                os.symlink(src, link_path)
            except OSError:
                (sessions_dir / f"{it['composerId']}.path").write_text(str(src) + "\n")
            body = "yes" if it["hasTranscript"] else "meta"
            lines.append(
                f"| {it['name'].replace('|', '/')} | {body} | {it.get('linkSource','')} | `{it['composerId']}` |"
            )
            md_src = src / "conversation.md"
            if md_src.exists():
                (dest / f"{it['composerId']}.md").write_text(md_src.read_text())

        (dest / "INDEX.md").write_text("\n".join(lines) + "\n")
        (dest / "sessions.json").write_text(json.dumps(unique_items, indent=2) + "\n")
        report["linked"][slug] = len(unique_items)
        print(f"{slug}: {len(unique_items)} sessions")

    MAP_PATH.write_text(json.dumps(product_map, indent=2) + "\n")
    (VAULT / "meta" / "unmatched-parents.json").write_text(
        json.dumps(unmatched[:1000], indent=2) + "\n"
    )
    (VAULT / "meta" / "link-report.json").write_text(json.dumps(report, indent=2) + "\n")
    print("unmatched parents:", len(unmatched))
    print("sources:", sources)
    print("Wrote", VAULT / "meta" / "link-report.json")
    return report


if __name__ == "__main__":
    link()
