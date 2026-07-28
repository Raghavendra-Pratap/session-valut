#!/usr/bin/env python3
"""Bootstrap an empty Session Vault data directory (safe for new clones)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import cursor_paths  # noqa: E402


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def bootstrap(vault: Path | None = None, *, force_meta: bool = False) -> dict:
    root = (vault or cursor_paths.vault_root()).expanduser().resolve()
    created = []

    for name in ("meta", "by-workspace", "by-product", "inbox", "checkpoints"):
        d = root / name
        if not d.exists():
            d.mkdir(parents=True, exist_ok=True)
            created.append(str(d.relative_to(root)))

    meta = root / "meta"
    map_path = meta / "product-map.json"
    assign_path = meta / "assignments.json"
    readme = root / "README.md"

    if force_meta or not map_path.exists():
        map_path.write_text("{}\n")
        created.append("meta/product-map.json")

    if force_meta or not assign_path.exists():
        assign_path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "session_products": {},
                    "workspace_products": {},
                    "archived_sessions": {},
                    "updated_at": utc_now(),
                },
                indent=2,
            )
            + "\n"
        )
        created.append("meta/assignments.json")

    if not readme.exists():
        readme.write_text(
            "# Session Vault (data)\n\n"
            "Local Cursor session data. **Do not commit** transcripts, "
            "assignments, or inbox events to public remotes.\n\n"
            f"Created: {utc_now()}\n"
            "Set `SESSION_VAULT` to this directory when running Session Vault tools.\n"
        )
        created.append("README.md")

    gitignore = root / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(
            "# Keep structure; ignore payload\n"
            "by-workspace/\n"
            "by-product/\n"
            "inbox/\n"
            "checkpoints/\n"
            "meta/*-report.json\n"
            "meta/unmatched-parents.json\n"
            "meta/scrape-cron.*\n"
            ".DS_Store\n"
        )
        created.append(".gitignore")

    return {"vault": str(root), "created": created}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--vault",
        help="Vault directory (default: SESSION_VAULT or ~/session-vault)",
    )
    ap.add_argument(
        "--force-meta",
        action="store_true",
        help="Overwrite empty product-map / assignments if missing only still safe",
    )
    args = ap.parse_args()
    report = bootstrap(Path(args.vault) if args.vault else None, force_meta=args.force_meta)
    print(json.dumps(report, indent=2))
