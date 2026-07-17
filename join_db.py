#!/usr/bin/env python3
"""
join_db.py — rebuild the SQLite databases from their committed chunks.
================================================================================
Counterpart to split_db.py. Reads db_parts/ (created by split_db.py and committed
to the repo), concatenates each database's .gz.NNN parts, decompresses, and writes
the original .db to the project root — but only for databases that are missing, so
it's a no-op on every start after the first.

Runs automatically when the app starts (works under gunicorn on Railway too, since
it's called at import time, not just under __main__). You can also run it directly:

    python join_db.py
"""

import gzip
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
PARTS_DIR = os.path.join(ROOT, "db_parts")
MANIFEST = os.path.join(PARTS_DIR, "manifest.json")


def _parts_for(db_name):
    """All chunk paths for a db, in order."""
    if not os.path.isdir(PARTS_DIR):
        return []
    parts = sorted(f for f in os.listdir(PARTS_DIR)
                   if f.startswith(db_name + ".gz."))
    return [os.path.join(PARTS_DIR, p) for p in parts]


def rebuild_one(db_name, expected_sha=None, verbose=True):
    dst = os.path.join(ROOT, db_name)
    if os.path.exists(dst):
        return True  # already present — nothing to do

    parts = _parts_for(db_name)
    if not parts:
        if verbose:
            print(f"  [join] {db_name}: no chunks in db_parts/ — skipping")
        return False

    if verbose:
        print(f"  [join] {db_name}: joining {len(parts)} part(s) ...",
              end="", flush=True)
    comp = b"".join(open(p, "rb").read() for p in parts)
    try:
        raw = gzip.decompress(comp)
    except Exception as e:
        if verbose:
            print(f" FAILED to decompress ({e}).")
        return False

    if expected_sha:
        got = hashlib.sha256(raw).hexdigest()
        if got != expected_sha:
            if verbose:
                print(" checksum MISMATCH — parts may be corrupt or incomplete.")
            return False

    tmp = dst + ".tmp"
    with open(tmp, "wb") as f:
        f.write(raw)
    os.replace(tmp, dst)  # atomic
    if verbose:
        print(f" -> {db_name} ({len(raw)//1024//1024} MB) ready.")
    return True


def ensure_databases(verbose=True):
    """Rebuild any missing .db from db_parts/. Returns list still missing."""
    shas = {}
    if os.path.exists(MANIFEST):
        try:
            man = json.load(open(MANIFEST))
            shas = {x["db"]: x.get("sha256") for x in man.get("files", [])}
        except Exception:
            pass

    # Which databases do we know about? manifest first, else infer from parts.
    known = list(shas) or sorted({
        f.split(".gz.")[0] for f in os.listdir(PARTS_DIR)
    } if os.path.isdir(PARTS_DIR) else [])

    if not known:
        return []  # no chunks shipped — nothing to rebuild (DBs may be present already)

    missing = []
    for db in known:
        ok = rebuild_one(db, expected_sha=shas.get(db), verbose=verbose)
        if not ok and not os.path.exists(os.path.join(ROOT, db)):
            missing.append(db)
    return missing


if __name__ == "__main__":
    import sys
    remaining = ensure_databases()
    if remaining:
        print("Still missing:", ", ".join(remaining))
    sys.exit(1 if remaining else 0)
