#!/usr/bin/env python3
"""
split_db.py — pack the large SQLite databases into GitHub-safe chunks.
================================================================================
GitHub rejects files over 100 MB (and the web uploader stops at 25 MB). Two of
our databases are bigger than that, so we can't commit them directly.

This script does, for each database:
    1. gzip-compress it        (367 MB of .db -> ~80 MB compressed)
    2. split the compressed stream into fixed-size parts (default 24 MB)
       named  <db>.gz.000, <db>.gz.001, ...

Commit the small .part files instead of the .db. At runtime, join_db.py (run
automatically on app startup) concatenates the parts and decompresses them back
into the original .db files.

Run this yourself whenever the databases change:
    python split_db.py

Output goes to  db_parts/  in the project root.
"""

import gzip
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
PARTS_DIR = os.path.join(ROOT, "db_parts")

DB_FILES = ["pharmascope.db", "pharmacopia.db", "ddi.db"]
CHUNK_SIZE = 24 * 1024 * 1024          # 24 MB — safely under GitHub's 25 MB web cap


def split_one(db_name):
    src = os.path.join(ROOT, db_name)
    if not os.path.exists(src):
        print(f"  ! {db_name} not found in project root — skipping")
        return None

    print(f"  {db_name}: compressing ...", end="", flush=True)
    raw = open(src, "rb").read()
    comp = gzip.compress(raw, compresslevel=9)
    sha = hashlib.sha256(raw).hexdigest()
    print(f" {len(raw)//1024//1024} MB -> {len(comp)//1024//1024} MB, splitting ...",
          end="", flush=True)

    # remove any stale parts for this db
    for f in os.listdir(PARTS_DIR):
        if f.startswith(db_name + ".gz."):
            os.remove(os.path.join(PARTS_DIR, f))

    n = 0
    for i in range(0, len(comp), CHUNK_SIZE):
        part = os.path.join(PARTS_DIR, f"{db_name}.gz.{n:03d}")
        with open(part, "wb") as fh:
            fh.write(comp[i:i + CHUNK_SIZE])
        n += 1
    print(f" {n} part(s).")

    return {"db": db_name, "parts": n, "sha256": sha,
            "raw_size": len(raw), "gz_size": len(comp)}


def main():
    os.makedirs(PARTS_DIR, exist_ok=True)
    manifest = {"chunk_size": CHUNK_SIZE, "files": []}
    print("Packing databases into GitHub-safe chunks ...")
    for db in DB_FILES:
        info = split_one(db)
        if info:
            manifest["files"].append(info)

    with open(os.path.join(PARTS_DIR, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)

    total_parts = sum(x["parts"] for x in manifest["files"])
    print(f"\nDone. {total_parts} part file(s) in db_parts/  (+ manifest.json)")
    print("Commit the db_parts/ folder. The .db files stay gitignored and are")
    print("rebuilt automatically on app startup (or via: python join_db.py).")


if __name__ == "__main__":
    main()
