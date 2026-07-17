# RxBench — a pharmacology workbench

Four previously-separate tools, now one Flask app behind a single scientific home
page. Three read one drug at different scales — its **structure**, its **clinical
use**, and its **place in the market** — and the fourth maps what happens **between**
drugs.

```
molecule  ──▶  medicine   ──▶  market      ──▶  each other
MolScope       Pharmacopia     PharmaScope       Interaxis
(structure)    (clinical use)  (price & cat.)    (interactions)
```

## The four instruments

| Route | Tool | Scale | What it answers | Data |
|---|---|---|---|---|
| `/molscope/` | **MolScope** | molecular (10⁻⁹ m) | Structure, drug-likeness, elemental composition | Live PubChem |
| `/pharmacopia/` | **Pharmacopia** | the patient | Uses, side effects, interactions, substitutes | `pharmacopia.db` (~248k) |
| `/pharmascope/` | **PharmaScope** | the market | Prices, generic equivalents, market analytics | `pharmascope.db` (253,973) |
| `/ddi/` | **Interaxis** | between drugs | Drug–drug interactions by direction, mechanism, severity | `ddi.db` (191,541) |

The home page at `/` is a launcher: three single-drug instruments in a scale ladder,
and the interaction index as a distinct relational band beneath them.

## Setup

Requires **Python 3.9+**.

```bash
pip install -r requirements.txt
```

Then supply the two databases (either is optional — a tool with no data is greyed
out on the home page, and the others still work):

- **PharmaScope** — put `medicine.csv` in the project root and run `python build_db.py`
  once. It writes `pharmascope.db` plus `static/pharmascope/stats.json` and
  `filters.json`. *If you already have `pharmascope.db`, just drop it in the root.*
- **Pharmacopia** — put `data.csv` in the project root. `pharmacopia.db` builds
  itself automatically the first time the server starts (a few seconds).
  *If you already have `pharmacopia.db`, just drop it in the root.*

Then run the whole suite:

```bash
python app.py
# → http://127.0.0.1:5000
```

MolScope needs no local data; it queries PubChem live (so it needs an internet
connection and the `requests` + `pubchempy` packages).

### Shipping the databases compressed (7-Zip)

The SQLite databases are large — too big for a normal GitHub upload. So they're
shipped compressed as a single **`databases.7z`**, and the app extracts them
automatically on first run.

**How it works:** put `databases.7z` in the project root (next to `app.py`). When
you run `python app.py`, `extract_db.py` unpacks any missing `.db` files before the
server starts. It uses `py7zr` (pure-Python, installed via requirements) — no
separate 7-Zip install needed. If a system `7z` binary is on your PATH, that's used
as a fallback.

The archive can store the databases either flat or under a subfolder; either works.
Expected contents:

```
databases.7z
├── pharmascope.db
├── pharmacopia.db
└── ddi.db
```

To (re)build the archive yourself:

```bash
# with the 7-Zip CLI
7z a databases.7z pharmascope.db pharmacopia.db ddi.db

# or in Python
python -c "import py7zr; z=py7zr.SevenZipFile('databases.7z','w'); [z.write(f,f) for f in ['pharmascope.db','pharmacopia.db','ddi.db']]; z.close()"
```

**On GitHub:** `.db` and `.csv` files are gitignored (see `.gitignore`). If
`databases.7z` is under ~25 MB you can commit it directly; if it's larger, attach it
to a **GitHub Release** (up to 2 GB per file) and link it from this README instead of
committing it. Users then download `databases.7z`, drop it in the project root, and
run the app — extraction is automatic.

You can also extract manually at any time:

```bash
python extract_db.py
```

### Adding Interaxis (the DDI index)

The backend (`suite/pharmadd.py`), its home-page card, and the `/ddi` mount are
already wired in. You just supply three things:

1. **Database** — drop `ddi.db` in the **project root** (next to `app.py`).
   Its tables are `interactions`, `drugs`, `meta`, and an FTS table `fts`.
2. **Templates** — put the tool's HTML in **`templates/ddi/`**:
   `index.html  checker.html  drug.html  explore.html  search.html  about.html  404.html`
3. **Static assets** — put its CSS/JS in **`static/ddi/`**.

Then namespace the frontend URLs so it works under `/ddi` (it was written to run at
the site root):

```bash
./namespace_ddi.sh
```

That script rewrites, inside your `templates/ddi/*.html` and `static/ddi/*.js`:
`/api/... → /ddi/api/...`, the page links (`/checker`, `/explore`, `/search`,
`/about`, `/drug/...` → `/ddi/...`), and `/static/... → /static/ddi/...`. Originals
are backed up to `templates/ddi/.orig/`.

Finally, paste the **back-to-bench badge** before `</body>` in `templates/ddi/index.html`
(copy the `<a href="/" ...>RXBENCH</a>` block from any other tool's HTML), so users
can return to the home page. Delete the two `_PUT_YOUR_..._HERE.txt` placeholders when
you're done.

If `ddi.db` is absent, the home page simply shows the Interaxis band greyed out; the
other tools are unaffected.

## Project structure

```
pharma-suite/
├── app.py                     # entry point — mounts all three blueprints + home page
├── build_db.py                # PharmaScope data pipeline: medicine.csv -> pharmascope.db
├── requirements.txt
├── medicine.csv               # (you provide) PharmaScope source data
├── data.csv                   # (you provide) Pharmacopia source data
├── pharmascope.db             # generated / provided
├── pharmacopia.db             # generated / provided
├── namespace_ddi.sh           # one-shot URL rewriter for the DDI frontend
├── suite/
│   ├── pharmascope.py         # blueprint  → /pharmascope
│   ├── pharmacopia.py         # blueprint  → /pharmacopia  (+ self-building index)
│   ├── molscope.py            # blueprint  → /molscope     (embeds its own frontend)
│   └── pharmadd.py            # blueprint  → /ddi          (Interaxis DDI index)
├── templates/
│   ├── home.html              # the bench — launcher
│   ├── pharmascope/index.html
│   ├── pharmacopia/index.html
│   └── ddi/                   # ← put the Interaxis templates here
└── static/
    ├── pharmascope/           # style.css, app.js, chart.umd.js, stats.json, filters.json
    └── ddi/                   # ← put the Interaxis CSS/JS here
```

## How it was combined

Each original app was a standalone `Flask(__name__)` server hard-coded to port 5000
with root-relative `/api/...` and `/static/...` URLs — so running them together would
have collided. The merge:

1. **Blueprints, not apps.** Each backend became a `Blueprint` with a `url_prefix`
   (`/pharmascope`, `/pharmacopia`, `/molscope`). One `app.py` registers all three.
2. **Namespaced URLs.** Every `/api/…` call and static reference was rewritten to sit
   under its tool's prefix, so nothing clashes.
3. **Shared databases at the root.** Both SQLite files live in the project root and are
   found by every blueprint regardless of where its code sits.
4. **Universal search.** The home page dispatches `?q=` into each tool; each tool's boot
   code was taught to honor it.
5. **Consistent navigation.** A small "← RxBench" badge sits in the corner of every tool
   to return to the bench.

## API endpoints (reference)

**PharmaScope** — `/pharmascope/api/` : `stats`, `filters`, `autocomplete?q=`,
`search?q&therapeutic_class&dosage_form&manufacturer&discontinued&combination&sort&page`,
`medicine/<id>`, `ingredient/<name>`

**Pharmacopia** — `/pharmacopia/api/` : `search?q&scope&class&form&habit&sort&page`,
`suggest?q=`, `medicine/<id>`, `basket` (POST), `classes`, `insights`, `export`

**MolScope** — `/molscope/api/` : `compound?q=`, `structure/<cid>`, `image/<cid>`,
`autocomplete?q=`

**Interaxis (DDI)** — `/ddi/api/` : `stats`, `autocomplete?q=`, `random_pair`,
`pair?a=&b=`, `check` (POST), `drug/<name>`, `network/<name>`, `search?q&sev&cat&dir&page`.
Pages: `/ddi/`, `/ddi/checker`, `/ddi/drug/<name>`, `/ddi/explore`, `/ddi/search`, `/ddi/about`.

**Suite** — `/api/health` : liveness + which datasets are present.

---

> A research and reference bench, not medical advice. Confirm any clinical decision —
> especially a substitution — with a qualified physician or pharmacist.
