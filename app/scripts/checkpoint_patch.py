#!/usr/bin/env python3
"""Write a code checkpoint patch into session-vault (not product git)."""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import cursor_paths  # noqa: E402

VAULT = cursor_paths.vault_root()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--chat-id", required=True)
    ap.add_argument("--cwd", required=True, help="Project working tree to diff")
    ap.add_argument("--note", default="")
    args = ap.parse_args()

    cwd = Path(args.cwd).resolve()
    out_dir = VAULT / "checkpoints" / args.chat_id
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    patch = out_dir / f"{ts}.patch"

    # Prefer git diff if repo; else skip
    r = subprocess.run(
        ["git", "diff", "HEAD"],
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    untracked = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard"],
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    body = r.stdout or ""
    if untracked.stdout.strip():
        body += "\n# untracked:\n" + untracked.stdout
    if not body.strip():
        body = "# (empty diff)\n"
    meta = f"# chat={args.chat_id}\n# cwd={cwd}\n# note={args.note}\n# at={ts}\n\n"
    patch.write_text(meta + body)
    print(f"Wrote {patch} ({len(body)} bytes diff)")


if __name__ == "__main__":
    main()
