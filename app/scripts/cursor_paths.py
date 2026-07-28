#!/usr/bin/env python3
"""Discover Cursor user data dirs and workspaces under scan roots / drives."""

from __future__ import annotations

import json
import os
import platform
import sqlite3
from pathlib import Path
from urllib.parse import unquote

HOME = Path.home()
SCRIPTS_DIR = Path(__file__).resolve().parent
SESSION_REPO = SCRIPTS_DIR.parent


def session_repo() -> Path:
    """Root of the session-dev (or exported app) checkout."""
    return SESSION_REPO


def vault_root() -> Path:
    """
    Resolve the local data directory (never ships with the git clone).

    Order:
      1. SESSION_VAULT env
      2. Sibling ../session-vault next to this repo (studio layout)
      3. ~/session-vault
    """
    env = os.environ.get("SESSION_VAULT", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    sibling = (SESSION_REPO.parent / "session-vault").resolve()
    if sibling.is_dir():
        return sibling
    return (HOME / "session-vault").resolve()


def ensure_vault(vault: Path | None = None) -> Path:
    """Create vault skeleton if missing; return resolved path."""
    root = (vault or vault_root()).expanduser().resolve()
    for name in ("meta", "by-workspace", "by-product", "inbox", "checkpoints"):
        (root / name).mkdir(parents=True, exist_ok=True)
    map_path = root / "meta" / "product-map.json"
    assign_path = root / "meta" / "assignments.json"
    if not map_path.exists():
        map_path.write_text("{}\n")
    if not assign_path.exists():
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        assign_path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "session_products": {},
                    "workspace_products": {},
                    "archived_sessions": {},
                    "updated_at": now,
                },
                indent=2,
            )
            + "\n"
        )
    return root


def _mac_candidates() -> list[Path]:
    return [
        HOME / "Library/Application Support/Cursor/User",
        HOME / "Library/Application Support/Cursor Nightly/User",
    ]


def _linux_candidates() -> list[Path]:
    return [
        HOME / ".config/Cursor/User",
        HOME / ".config/Cursor Nightly/User",
    ]


def _windows_candidates() -> list[Path]:
    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        return []
    base = Path(appdata)
    return [
        base / "Cursor" / "User",
        base / "Cursor Nightly" / "User",
    ]


def candidate_cursor_user_dirs() -> list[Path]:
    env = os.environ.get("CURSOR_USER_DIR", "").strip()
    out: list[Path] = []
    if env:
        out.append(Path(env).expanduser())
    system = platform.system()
    if system == "Darwin":
        out.extend(_mac_candidates())
    elif system == "Linux":
        out.extend(_linux_candidates())
    elif system == "Windows":
        out.extend(_windows_candidates())
    else:
        out.extend(_mac_candidates())
        out.extend(_linux_candidates())
    # de-dupe preserving order
    seen: set[str] = set()
    uniq: list[Path] = []
    for p in out:
        key = str(p)
        if key in seen:
            continue
        seen.add(key)
        uniq.append(p)
    return uniq


def find_cursor_user_dir() -> Path | None:
    for p in candidate_cursor_user_dirs():
        if (p / "globalStorage" / "state.vscdb").exists():
            return p
        if (p / "workspaceStorage").is_dir():
            return p
    return None


def cursor_paths(user_dir: Path | None = None) -> dict[str, Path | None]:
    user = user_dir or find_cursor_user_dir()
    if not user:
        return {
            "user_dir": None,
            "workspace_storage": None,
            "global_db": None,
            "projects": HOME / ".cursor" / "projects",
        }
    return {
        "user_dir": user,
        "workspace_storage": user / "workspaceStorage",
        "global_db": user / "globalStorage" / "state.vscdb",
        "projects": HOME / ".cursor" / "projects",
    }


def _decode_folder_uri(raw: str) -> str:
    path = raw or ""
    if path.startswith("file://"):
        path = unquote(path[7:])
        # Windows file:///C:/...
        if path.startswith("/") and len(path) > 2 and path[2] == ":":
            path = path[1:]
    return path


def load_workspace_map(workspace_storage: Path | None = None) -> dict[str, dict]:
    store = workspace_storage
    if store is None:
        store = cursor_paths()["workspace_storage"]
    out: dict[str, dict] = {}
    if not store or not store.is_dir():
        return out
    for d in store.iterdir():
        if not d.is_dir():
            continue
        wj = d / "workspace.json"
        if not wj.exists():
            continue
        try:
            meta = json.loads(wj.read_text())
        except Exception:
            continue
        path = _decode_folder_uri(meta.get("folder") or meta.get("workspace") or "")
        out[d.name] = {
            "path": path,
            "type": "workspace" if "workspace" in meta else "folder",
            "storage": str(d),
        }
    return out


def parse_roots(raw: str | list[str] | None) -> list[Path]:
    if raw is None:
        env = os.environ.get("SESSION_SCAN_ROOTS", "").strip()
        if not env:
            return []
        parts = [p.strip() for p in env.split(os.pathsep if os.pathsep in env else ",")]
    elif isinstance(raw, str):
        parts = [p.strip() for p in raw.replace(",", os.pathsep).split(os.pathsep)]
    else:
        parts = list(raw)
    roots: list[Path] = []
    for p in parts:
        if not p:
            continue
        path = Path(p).expanduser()
        try:
            path = path.resolve()
        except OSError:
            pass
        if path.exists():
            roots.append(path)
    return roots


def path_under_roots(path: str, roots: list[Path]) -> bool:
    if not roots:
        return True
    if not path or path == "(unknown)":
        return False
    try:
        target = Path(path).expanduser().resolve()
    except OSError:
        target = Path(path)
    for root in roots:
        try:
            target.relative_to(root)
            return True
        except ValueError:
            # also allow prefix match for unresolved / missing paths
            if str(target).startswith(str(root)):
                return True
    return False


def workspaces_under_roots(
    roots: list[Path] | None = None,
    *,
    workspace_storage: Path | None = None,
) -> list[dict]:
    roots = roots if roots is not None else parse_roots(None)
    ws_map = load_workspace_map(workspace_storage)
    items = []
    for wsid, info in ws_map.items():
        path = info.get("path") or ""
        if roots and not path_under_roots(path, roots):
            continue
        items.append(
            {
                "workspaceId": wsid,
                "path": path,
                "type": info.get("type"),
                "storage": info.get("storage"),
                "exists": bool(path) and Path(path).exists(),
            }
        )
    items.sort(key=lambda x: (x.get("path") or "").lower())
    return items


def composer_counts_by_workspace(global_db: Path | None = None) -> dict[str, int]:
    gdb = global_db or cursor_paths()["global_db"]
    counts: dict[str, int] = {}
    if not gdb or not Path(gdb).exists():
        return counts
    con = sqlite3.connect(f"file:{gdb}?mode=ro", uri=True)
    try:
        cur = con.cursor()
        for wsid, n in cur.execute(
            """
            SELECT workspaceId, COUNT(*) FROM composerHeaders
            WHERE workspaceId IS NOT NULL
            GROUP BY workspaceId
            """
        ):
            counts[str(wsid)] = int(n)
    except sqlite3.Error:
        return counts
    finally:
        con.close()
    return counts


def scan_drive_for_cursor_markers(
    root: Path,
    *,
    max_depth: int = 4,
    max_hits: int = 200,
) -> dict:
    """
    Walk a drive/folder for Cursor/VS Code project markers.
    Shallow by default — not a full-disk crawl.
    """
    root = root.expanduser()
    try:
        root = root.resolve()
    except OSError:
        pass
    hits_workspace: list[dict] = []
    hits_cursor_dir: list[dict] = []
    if not root.is_dir():
        return {
            "root": str(root),
            "ok": False,
            "error": "root is not a directory",
            "code_workspaces": [],
            "cursor_project_dirs": [],
        }

    root_depth = len(root.parts)
    try:
        for dirpath, dirnames, filenames in os.walk(root):
            p = Path(dirpath)
            depth = len(p.parts) - root_depth
            if depth > max_depth:
                dirnames[:] = []
                continue
            # prune heavy / irrelevant trees
            skip = {
                "node_modules",
                ".git",
                "dist",
                "build",
                ".venv",
                "venv",
                "__pycache__",
                "Library",
                "System",
                "Applications",
                ".Trash",
            }
            dirnames[:] = [d for d in dirnames if d not in skip and not d.startswith(".")]

            for name in filenames:
                if name.endswith(".code-workspace"):
                    hits_workspace.append(
                        {
                            "path": str(p / name),
                            "kind": "code-workspace",
                        }
                    )
                    if len(hits_workspace) >= max_hits:
                        break
            if ".cursor" in dirnames or (p / ".cursor").is_dir():
                hits_cursor_dir.append(
                    {
                        "path": str(p),
                        "kind": "cursor-dir",
                    }
                )
            if len(hits_workspace) >= max_hits and len(hits_cursor_dir) >= max_hits:
                break
    except OSError as e:
        return {
            "root": str(root),
            "ok": False,
            "error": str(e),
            "code_workspaces": hits_workspace,
            "cursor_project_dirs": hits_cursor_dir,
        }

    return {
        "root": str(root),
        "ok": True,
        "max_depth": max_depth,
        "code_workspaces": hits_workspace[:max_hits],
        "cursor_project_dirs": hits_cursor_dir[:max_hits],
        "counts": {
            "code_workspaces": len(hits_workspace),
            "cursor_project_dirs": len(hits_cursor_dir),
        },
    }


def default_scan_roots() -> list[Path]:
    """Prefer SESSION_SCAN_ROOTS; else common project parent folders if present."""
    env_roots = parse_roots(None)
    if env_roots:
        return env_roots
    candidates = [
        HOME / "Developer",
        HOME / "Projects",
        HOME / "repos",
        HOME / "code",
        HOME / "src",
        SESSION_REPO.parent,  # monorepo parent when cloned as …/session-dev
    ]
    found: list[Path] = []
    seen: set[str] = set()
    for p in candidates:
        try:
            r = p.resolve()
        except OSError:
            r = p
        key = str(r)
        if key in seen or not r.is_dir():
            continue
        # Avoid treating home itself as a scan root
        if r == HOME:
            continue
        seen.add(key)
        found.append(r)
    return found


def list_mounted_volumes() -> list[dict]:
    """Return external / secondary volumes (macOS /Volumes, Linux /media|/mnt)."""
    out: list[dict] = []
    system = platform.system()
    if system == "Darwin":
        base = Path("/Volumes")
        if base.is_dir():
            for p in sorted(base.iterdir()):
                if not p.is_dir():
                    continue
                name = p.name
                # Skip the boot volume alias when possible
                if name in {"Macintosh HD", "Macintosh HD - Data"}:
                    continue
                out.append({"path": str(p), "label": name, "kind": "volume"})
    elif system == "Linux":
        for base in (Path("/media"), Path("/mnt"), Path(f"/media/{HOME.name}")):
            if not base.is_dir():
                continue
            for p in sorted(base.iterdir()):
                if p.is_dir():
                    out.append({"path": str(p), "label": p.name, "kind": "volume"})
    return out


def classify_workspace_path(path: str) -> dict:
    """Attach volume/group metadata for UI grouping."""
    raw = path or ""
    try:
        p = Path(raw).expanduser()
        resolved = p.resolve() if p.exists() else p
    except OSError:
        resolved = Path(raw)

    s = str(resolved)
    home = str(HOME)
    noisy = False
    group = "other"
    label = "Other"

    if not raw or raw == "(unknown)":
        group, label, noisy = "unknown", "Unknown", True
    elif s.startswith("/Applications") or "/Applications/" in s:
        group, label, noisy = "apps", "Applications", True
    elif s == home or s == str(HOME):
        group, label, noisy = "home", "Home folder", True
    elif s.startswith("/Volumes/"):
        parts = Path(s).parts
        vol = parts[2] if len(parts) > 2 else "Volume"
        group, label, noisy = f"volume:{vol}", vol, False
    elif s.startswith(home + "/Developer") or s.startswith(home + "/Projects"):
        group, label = "developer", "Developer"
    elif s.startswith(home + "/"):
        # e.g. ~/Base, ~/Data_Studio — real projects, not the home root itself
        group, label = "home-projects", "Home projects"
    else:
        group, label = "other", "Other"

    return {
        "group": group,
        "groupLabel": label,
        "noisy": noisy,
        "short": s.replace(home, "~") if s.startswith(home) else s,
    }


def enrich_workspace(item: dict, composer_count: int = 0) -> dict:
    meta = classify_workspace_path(item.get("path") or "")
    item = {**item, **meta, "composerCount": composer_count}
    return item


def suggested_scan_roots() -> list[dict]:
    """Chips for the Mapper: Developer, common folders, mounted volumes."""
    chips: list[dict] = []
    seen: set[str] = set()

    def add(path: Path, label: str, kind: str) -> None:
        try:
            r = path.expanduser().resolve()
        except OSError:
            r = path.expanduser()
        key = str(r)
        if key in seen or not r.is_dir():
            return
        seen.add(key)
        chips.append({"path": key, "label": label, "kind": kind})

    for r in default_scan_roots():
        add(r, r.name or str(r), "project-root")
    add(HOME / "Developer", "Developer", "project-root")
    add(HOME / "Projects", "Projects", "project-root")
    for vol in list_mounted_volumes():
        add(Path(vol["path"]), vol["label"], "volume")
    return chips


def discover(
    roots: list[Path] | None = None,
    *,
    walk: bool = False,
    all_workspaces: bool = False,
) -> dict:
    """Full discovery report for CLI / API."""
    paths = cursor_paths()
    if all_workspaces:
        roots = []
    elif roots is None:
        roots = default_scan_roots()

    ws = workspaces_under_roots(
        roots if not all_workspaces else [],
        workspace_storage=paths["workspace_storage"],
    )
    counts = composer_counts_by_workspace(paths["global_db"])
    enriched = [
        enrich_workspace(item, counts.get(item["workspaceId"], 0)) for item in ws
    ]
    enriched.sort(
        key=lambda w: (-(w.get("composerCount") or 0), (w.get("path") or "").lower())
    )

    with_chats = [w for w in enriched if (w.get("composerCount") or 0) > 0]
    useful = [w for w in enriched if not w.get("noisy")]
    by_group: dict[str, dict] = {}
    for w in enriched:
        g = w.get("group") or "other"
        bucket = by_group.setdefault(
            g,
            {
                "id": g,
                "label": w.get("groupLabel") or g,
                "workspaces": 0,
                "with_composers": 0,
            },
        )
        bucket["workspaces"] += 1
        if (w.get("composerCount") or 0) > 0:
            bucket["with_composers"] += 1

    report: dict = {
        "cursor": {
            "found": paths["user_dir"] is not None,
            "user_dir": str(paths["user_dir"]) if paths["user_dir"] else None,
            "global_db": str(paths["global_db"]) if paths["global_db"] else None,
            "global_db_exists": bool(
                paths["global_db"] and Path(paths["global_db"]).exists()
            ),
            "workspace_storage": (
                str(paths["workspace_storage"]) if paths["workspace_storage"] else None
            ),
            "projects": str(paths["projects"]) if paths["projects"] else None,
            "candidates": [str(p) for p in candidate_cursor_user_dirs()],
        },
        "scope": "all" if all_workspaces else "roots",
        "roots": [str(r) for r in roots],
        "suggested_roots": suggested_scan_roots(),
        "volumes": list_mounted_volumes(),
        "workspaces": enriched,
        "stats": {
            "workspaces": len(enriched),
            "with_composers": len(with_chats),
            "useful": len(useful),
            "noisy": sum(1 for w in enriched if w.get("noisy")),
            "path_missing": sum(1 for w in enriched if not w.get("exists")),
        },
        "groups": sorted(
            by_group.values(),
            key=lambda g: (-g["with_composers"], -g["workspaces"], g["label"]),
        ),
        "drive_scan": None,
    }
    if walk and roots:
        report["drive_scan"] = scan_drive_for_cursor_markers(roots[0])
    return report


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--root",
        action="append",
        default=[],
        help="Scan root / drive (repeatable). Also SESSION_SCAN_ROOTS.",
    )
    ap.add_argument(
        "--walk",
        action="store_true",
        help="Also walk the first root for .code-workspace / .cursor markers",
    )
    ap.add_argument(
        "--all",
        action="store_true",
        help="List every Cursor workspace (ignore roots)",
    )
    args = ap.parse_args()
    roots = parse_roots(args.root) if args.root else None
    print(
        json.dumps(
            discover(roots, walk=args.walk, all_workspaces=args.all),
            indent=2,
        )
    )