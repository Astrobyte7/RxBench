# Deploying RxBench (GitHub + Railway)

The three SQLite databases are large (367 MB total). Two of them exceed GitHub's
100 MB per-file limit, so they **cannot** be committed directly. Instead they're
**compressed and split into ~24 MB chunks** in `db_parts/`, which you commit. The
app rebuilds the real `.db` files from those chunks automatically on startup — both
locally and on Railway.

```
367 MB of .db  ──split_db.py──▶  db_parts/  (80 MB, 5 chunks ≤24 MB)  ──commit──▶ GitHub
                                          │
                                 join_db.py (runs at app startup)
                                          ▼
                                367 MB of .db rebuilt on the server
```

---

## One-time: pack the databases

With your three `.db` files in the project root:

```bash
python split_db.py
```

This writes `db_parts/` (the chunks + `manifest.json`). Re-run it whenever the
databases change.

---

## Push to GitHub

`.db`, `.csv`, and `.7z` are gitignored; **`db_parts/` is committed.**

```bash
git init
git add .
git commit -m "RxBench suite + chunked databases"
git branch -M main
git remote add origin https://github.com/<you>/<repo>.git
git push -u origin main
```

Every chunk is under 25 MB, so even the GitHub web uploader would accept them — but
`git push` is easier. Nothing here trips the 100 MB limit.

---

## Deploy on Railway

Railway builds straight from the repo. The included files make it work:

- **`Procfile`** → `web: gunicorn app:app --bind 0.0.0.0:$PORT ...`
  (Railway sets `$PORT`; the app must not hard-code 5000.)
- **`runtime.txt`** / **`.python-version`** → pins Python 3.11
- **`requirements.txt`** → includes `gunicorn`
- **`app.py`** rebuilds the databases at *import* time, so it works under gunicorn
  (which never runs the `__main__` block).

### Option 1 — from GitHub (recommended)
1. Go to railway.app → **New Project → Deploy from GitHub repo**.
2. Pick your repo. Railway auto-detects Python, installs `requirements.txt`, and
   runs the `Procfile`.
3. On first boot the logs show:
   ```
   [join] pharmascope.db: joining 2 part(s) ... -> ready.
   [join] pharmacopia.db: joining 2 part(s) ... -> ready.
   [join] ddi.db: joining 1 part(s) ... -> ready.
   ```
4. Open the generated URL. Under **Settings → Networking**, click *Generate Domain*
   if you don't have a public URL yet.

### Option 2 — from your machine, no GitHub (Railway CLI)
```bash
npm i -g @railway/cli
railway login
railway init
railway up          # uploads this folder (db_parts included) and builds it
```

---

## How the rebuild behaves

- Runs on **every startup** but only rebuilds databases that are **missing**, so it's
  a no-op after the first boot (and instant on warm restarts within the same deploy).
- Railway's filesystem is **ephemeral** — it resets on each new deploy/restart. That's
  fine here: the chunks are in the image, so the `.db` files are simply rebuilt each
  time the container starts. First boot after a deploy takes a few extra seconds to
  decompress; after that it's cached for the life of the container.
- Rebuild is verified against a SHA-256 in `manifest.json`, so a truncated or corrupt
  chunk is caught rather than silently serving a broken database.

## Notes on resources
- Decompressing 367 MB needs a little RAM and ~370 MB of disk in the container.
  Railway's default plan handles this; if you hit a memory limit, lower gunicorn
  `--workers` to 1 in the `Procfile` (each worker is independent but the rebuild
  happens once before workers fork).
- MolScope calls PubChem live, so the deployed app needs outbound internet (Railway
  allows this by default).

## Local run is unchanged
```bash
pip install -r requirements.txt
python join_db.py     # optional; app also does this automatically
python app.py         # http://127.0.0.1:5000
```
