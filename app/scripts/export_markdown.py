#!/usr/bin/env python3
"""Export / print product vault pack paths for reuse."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import cursor_paths  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--product", required=True, help="Product slug e.g. folio, mosaic")
    args = ap.parse_args()
    vault = cursor_paths.vault_root()
    dest = vault / "by-product" / args.product
    index = dest / "INDEX.md"
    if not index.exists():
        raise SystemExit(
            f"No pack for {args.product}. Run scrape_cursor.py && link_products.py first."
        )
    print(index.read_text())
    print(f"\nPack directory: {dest}")
    print("Attach INDEX.md or individual *.md files in a new product chat.")


if __name__ == "__main__":
    main()
