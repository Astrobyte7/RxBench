"""
RxBench — unified scientific pharmacology workbench
===================================================
One Flask server that mounts three previously-separate tools as blueprints, plus
a single home page ("the bench") that routes you into whichever instrument fits
the question in front of you.

    /                     the bench — home / launcher / universal search
    /pharmascope/...      market intelligence over 253,973 Indian products
    /pharmacopia/...      clinical medicine index over ~248k rows (uses/side-effects)
    /molscope/...         molecular explorer over PubChem (3D structure, drug-likeness)
    /ddi/...              drug–drug interaction index (191,541 interactions)
    /api/health           liveness + which datasets are present

Run:
    pip install -r requirements.txt
    python build_db.py          # builds pharmascope.db from medicine.csv (one time)
    python app.py               # pharmacopia.db self-builds from data.csv on first hit
    open http://127.0.0.1:5000

Both SQLite databases live in the project root. If you already have them, just
drop them next to this file and run. Nothing here is medical advice.
"""

import os
import sqlite3

from flask import Flask, render_template, jsonify

from suite.pharmascope import bp as pharmascope_bp, DB_PATH as PHARMASCOPE_DB
from suite.pharmacopia import bp as pharmacopia_bp, DB_PATH as PHARMACOPIA_DB, ensure_db as ensure_pharmacopia_db
from suite.molscope import bp as molscope_bp
from suite.pharmadd import bp as pharmadd_bp, DB_PATH as PHARMADD_DB

ROOT = os.path.dirname(os.path.abspath(__file__))

# --------------------------------------------------------------------------- #
#  Startup: rebuild databases from committed chunks (db_parts/) if missing.
#  This runs at IMPORT time, so it works under gunicorn on Railway as well as
#  the local dev server. It's a no-op once the .db files exist.
# --------------------------------------------------------------------------- #
try:
    from join_db import ensure_databases as _rebuild_dbs
    _rebuild_dbs()
except Exception as e:                       # never block startup on this
    print(f"  [join] skipped ({e})")

# Optional: also support a .7z archive if that's how you shipped them.
try:
    from extract_db import ensure_databases as _extract_dbs
    _extract_dbs(verbose=False)
except Exception:
    pass

app = Flask(
    __name__,
    template_folder=os.path.join(ROOT, "templates"),
    static_folder=os.path.join(ROOT, "static"),
)

app.register_blueprint(pharmascope_bp)
app.register_blueprint(pharmacopia_bp)
app.register_blueprint(molscope_bp)
app.register_blueprint(pharmadd_bp)


# --------------------------------------------------------------------------- #
#  Dataset presence — the home page dims tools whose data is missing.
# --------------------------------------------------------------------------- #
def _count_rows(db_path, table):
    if not os.path.exists(db_path):
        return None
    try:
        con = sqlite3.connect(db_path)
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        con.close()
        return int(n)
    except Exception:
        return None


def dataset_status():
    ps = _count_rows(PHARMASCOPE_DB, "medicines")
    pc = _count_rows(PHARMACOPIA_DB, "medicines")
    dd = _count_rows(PHARMADD_DB, "interactions")
    return {
        "pharmascope": {"ready": ps is not None, "rows": ps},
        "pharmacopia": {"ready": pc is not None, "rows": pc},
        # MolScope is a live PubChem client — always available if online.
        "molscope": {"ready": True, "rows": None},
        "pharmadd": {"ready": dd is not None, "rows": dd},
    }


@app.route("/")
def home():
    return render_template("home.html", status=dataset_status())


@app.route("/api/health")
def health():
    return jsonify({"ok": True, "datasets": dataset_status()})


if __name__ == "__main__":
    print("\n  RxBench → http://127.0.0.1:5000\n")
    for name, s in dataset_status().items():
        tag = "ready" if s["ready"] else "no data"
        rows = f' ({s["rows"]:,} rows)' if s["rows"] else ""
        print(f"    · {name:<12} {tag}{rows}")
    print()
    # Local dev server only. On Railway, gunicorn serves `app` (see Procfile).
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
