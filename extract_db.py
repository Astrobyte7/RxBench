"""
extract_db.py — make the databases available from a compressed 7z archive.
================================================================================
The SQLite databases (pharmascope.db, pharmacopia.db, ddi.db) are too big for a
normal GitHub upload, so they're shipped compressed as a single .7z. SQLite can't
read a database inside an archive, so this module extracts the .db files to the
project root the first time the app starts (only the ones that are missing).

It works three ways, in order of preference:
  1. py7zr           — pure-Python, no external install  (pip install py7zr)
  2. the `7z` / `7za` command-line tool, if on PATH
  3. clear instructions if neither is available

Drop your archive (any of these names) in the project root:
    databases.7z   |   pharma-suite.7z   |   db.7z   |   *.7z

Called automatically from app.py — you normally don't run this yourself, but you
can:  python extract_db.py
"""

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))

# The databases the suite uses. Any that are missing will be extracted.
DB_FILES = ["pharmascope.db", "pharmacopia.db", "ddi.db"]

# Archive names we'll look for, in order.
ARCHIVE_CANDIDATES = ["databases.7z", "pharma-suite.7z", "db.7z", "dbs.7z"]


def _find_archive():
    """Return the path to a .7z archive in ROOT, or None."""
    for name in ARCHIVE_CANDIDATES:
        p = os.path.join(ROOT, name)
        if os.path.exists(p):
            return p
    # fall back to the first *.7z we find
    for f in sorted(os.listdir(ROOT)):
        if f.lower().endswith(".7z"):
            return os.path.join(ROOT, f)
    return None


def _missing_dbs():
    return [d for d in DB_FILES if not os.path.exists(os.path.join(ROOT, d))]


def _extract_with_py7zr(archive, names):
    """Extract just the wanted files using the pure-Python py7zr. Returns True/False."""
    try:
        import py7zr
    except ImportError:
        return False
    try:
        with py7zr.SevenZipFile(archive, mode="r") as z:
            entries = z.getnames()
            # match by basename so it works whether or not the archive has folders
            wanted = [e for e in entries
                      if os.path.basename(e) in names]
            if not wanted:
                # archive doesn't contain the db names we expected
                print(f"  [extract] archive has: {entries}")
                return False
            z.extract(path=ROOT, targets=wanted)
        # if the archive stored them under a subfolder, move them up to ROOT
        for e in wanted:
            base = os.path.basename(e)
            src = os.path.join(ROOT, e)
            dst = os.path.join(ROOT, base)
            if src != dst and os.path.exists(src):
                shutil.move(src, dst)
        return True
    except Exception as e:
        print(f"  [extract] py7zr failed: {e}")
        return False


def _extract_with_cli(archive):
    """Extract using the system 7z / 7za binary. Returns True/False."""
    exe = shutil.which("7z") or shutil.which("7za") or shutil.which("7zr")
    if not exe:
        return False
    try:
        # -y = assume yes, -o = output dir (no space after -o), e = extract flat
        subprocess.run([exe, "e", "-y", f"-o{ROOT}", archive],
                       check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        return True
    except Exception as e:
        print(f"  [extract] {exe} failed: {e}")
        return False


def ensure_databases(verbose=True):
    """Extract any missing .db files from a .7z archive in the project root.

    Returns the list of databases still missing afterwards (empty = all good).
    Never raises — the app can still run with whichever DBs are present.
    """
    missing = _missing_dbs()
    if not missing:
        return []  # everything already extracted

    archive = _find_archive()
    if not archive:
        if verbose:
            print("  [extract] Missing databases:", ", ".join(missing))
            print("  [extract] No .7z archive found in the project root.")
            print("  [extract] Put databases.7z next to app.py, or place the "
                  ".db files there directly.")
        return missing

    if verbose:
        print(f"  [extract] Databases missing: {', '.join(missing)}")
        print(f"  [extract] Extracting from {os.path.basename(archive)} ...")

    ok = _extract_with_py7zr(archive, set(missing)) or _extract_with_cli(archive)

    still = _missing_dbs()
    if verbose:
        if not still:
            print("  [extract] Done — all databases ready.")
        elif ok:
            print(f"  [extract] Extracted, but still missing: {', '.join(still)}")
            print("  [extract] Check that the archive actually contains: "
                  + ", ".join(DB_FILES))
        else:
            print("  [extract] Could not extract. Install the reader:")
            print("            pip install py7zr")
            print("     ...or install 7-Zip and ensure `7z` is on your PATH,")
            print("     ...or just extract the .7z yourself into this folder.")
    return still


if __name__ == "__main__":
    remaining = ensure_databases()
    sys.exit(1 if remaining else 0)
