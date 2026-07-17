#!/usr/bin/env python3
"""
Interaxis — an interactive drug–drug interaction (DDI) reference.

Flask application serving a scientific interface over a classified DDI
knowledge base of 191,541 interactions across 1,701 drugs.

Run:
    python build_db.py      # once, to generate ddi.db
    python app.py           # http://127.0.0.1:5000
"""

import json
import os
import re
import sqlite3
import logging

from flask import Blueprint, g, jsonify, render_template, request, abort

log = logging.getLogger("interaxis")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                       # project root (where ddi.db lives)
DB_PATH = os.path.join(ROOT, "ddi.db")

bp = Blueprint("pharmadd", __name__, url_prefix="/ddi")


# ---------------------------------------------------------------------------
# Schema check — surfaced clearly at first request instead of as a 500.
# ---------------------------------------------------------------------------
def db_health():
    """Return (ok, message). Checks that ddi.db has the tables the app needs."""
    if not os.path.exists(DB_PATH):
        return False, f"ddi.db not found at {DB_PATH}"
    try:
        con = sqlite3.connect(DB_PATH)
        have = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
        con.close()
    except sqlite3.Error as e:
        return False, f"cannot open ddi.db: {e}"
    need = {"drugs", "interactions", "meta"}
    missing = need - have
    if missing:
        return False, ("ddi.db is missing table(s): " + ", ".join(sorted(missing))
                       + ". Rebuild it with the Interaxis build_db.py.")
    return True, "ok"


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------
def db():
    if "db" not in g:
        if not os.path.exists(DB_PATH):
            raise RuntimeError(
                "ddi.db not found. Run `python build_db.py` first.")
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@bp.teardown_app_request
def close_db(_exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def meta(key, default=None):
    """Read a precomputed stat from the meta table.

    Resilient by design: if ddi.db has no `meta` table (or the row is missing
    or not valid JSON), return `default` and log a one-line warning instead of
    raising — so a schema mismatch degrades to empty stats rather than a 500.
    """
    try:
        row = db().execute(
            "SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    except sqlite3.OperationalError as e:
        log.warning("meta(%r): %s — is the `meta` table present in ddi.db? "
                    "Rebuild with the Interaxis build_db.py if not.", key, e)
        return default
    if not row:
        return default
    try:
        return json.loads(row["value"])
    except (ValueError, TypeError):
        # value stored as a plain number/string rather than JSON
        return row["value"]


def resolve_drug(name):
    """Case-insensitive exact resolve of a drug name -> canonical name or None."""
    try:
        row = db().execute(
            "SELECT name FROM drugs WHERE name_lc = ?",
            (name.strip().lower(),)).fetchone()
    except sqlite3.OperationalError as e:
        log.warning("resolve_drug(%r): %s — check the `drugs` table schema "
                    "(expects columns name, name_lc).", name, e)
        return None
    return row["name"] if row else None


SEV_ORDER = {"Major": 3, "Moderate": 2, "Minor": 1}


def fts_quote(q):
    """Sanitise a user query into a safe FTS5 prefix query."""
    tokens = re.findall(r"[A-Za-z0-9]+", q)
    if not tokens:
        return None
    return " ".join(f'"{t}"*' for t in tokens[:8])


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
@bp.route("/")
def index():
    return render_template("ddi/index.html",
                           total=meta("total", 0),
                           n_drugs=meta("drugs", 0),
                           severities=meta("severities", {}),
                           directions=meta("directions", {}))


@bp.route("/checker")
def checker():
    return render_template("ddi/checker.html")


@bp.route("/drug/<path:name>")
def drug_page(name):
    canon = resolve_drug(name)
    if not canon:
        abort(404)
    return render_template("ddi/drug.html", drug=canon)


@bp.route("/explore")
def explore():
    return render_template("ddi/explore.html")


@bp.route("/search")
def search_page():
    return render_template("ddi/search.html", q=request.args.get("q", ""))


@bp.route("/about")
def about():
    return render_template("ddi/about.html",
                           total=meta("total", 0),
                           n_drugs=meta("drugs", 0))


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
@bp.route("/api/stats")
def api_stats():
    return jsonify({
        "total": meta("total", 0),
        "drugs": meta("drugs", 0),
        "categories": meta("categories", {}),
        "severities": meta("severities", {}),
        "directions": meta("directions", {}),
        "activities": meta("activities", {}),
        "top_drugs": meta("top_drugs", []),
    })


@bp.route("/api/autocomplete")
def api_autocomplete():
    q = request.args.get("q", "").strip().lower()
    if len(q) < 1:
        return jsonify([])
    # prefix matches first, then substring
    rows = db().execute(
        """SELECT name, n, major FROM drugs
           WHERE name_lc LIKE ?
           ORDER BY (name_lc LIKE ?) DESC, n DESC
           LIMIT 12""",
        (f"%{q}%", f"{q}%")
    ).fetchall()
    return jsonify([{"name": r["name"], "n": r["n"], "major": r["major"]}
                    for r in rows])


@bp.route("/api/random_pair")
def api_random_pair():
    """A random interacting pair — biased toward higher-severity for interest."""
    row = db().execute(
        """SELECT drug1, drug2 FROM interactions
           WHERE risk = 3 ORDER BY RANDOM() LIMIT 1"""
    ).fetchone()
    if not row:
        row = db().execute(
            "SELECT drug1, drug2 FROM interactions ORDER BY RANDOM() LIMIT 1"
        ).fetchone()
    return jsonify({"a": row["drug1"], "b": row["drug2"]})


@bp.route("/api/pair")
def api_pair():
    a = resolve_drug(request.args.get("a", ""))
    b = resolve_drug(request.args.get("b", ""))
    if not a or not b:
        return jsonify({"error": "unknown drug", "interactions": []}), 404
    rows = db().execute(
        """SELECT description, direction, category, activity, subject, object,
                  severity, risk
           FROM interactions
           WHERE (drug1=? AND drug2=?) OR (drug1=? AND drug2=?)
           ORDER BY risk DESC""",
        (a, b, b, a)
    ).fetchall()
    return jsonify({"a": a, "b": b,
                    "interactions": [dict(r) for r in rows]})


@bp.route("/api/check", methods=["POST"])
def api_check():
    """All pairwise interactions among a set of drugs (regimen screen)."""
    data = request.get_json(force=True, silent=True) or {}
    names = data.get("drugs", [])[:25]
    resolved, unknown = [], []
    for nm in names:
        c = resolve_drug(nm)
        (resolved if c else unknown).append(c or nm)
    # dedupe, preserve order
    seen, drugs = set(), []
    for d in resolved:
        if d not in seen:
            seen.add(d)
            drugs.append(d)

    con = db()
    pairs = []
    matrix = {}  # "i-j" -> worst risk
    counts = {"Major": 0, "Moderate": 0, "Minor": 0}
    for i in range(len(drugs)):
        for j in range(i + 1, len(drugs)):
            a, b = drugs[i], drugs[j]
            rows = con.execute(
                """SELECT description, direction, category, activity,
                          subject, object, severity, risk
                   FROM interactions
                   WHERE (drug1=? AND drug2=?) OR (drug1=? AND drug2=?)
                   ORDER BY risk DESC""",
                (a, b, b, a)
            ).fetchall()
            if rows:
                worst = rows[0]["risk"]
                sev = rows[0]["severity"]
                counts[sev] += 1
                matrix[f"{i}-{j}"] = {"risk": worst, "severity": sev,
                                      "count": len(rows)}
                pairs.append({
                    "a": a, "b": b, "i": i, "j": j,
                    "worst_risk": worst, "worst_severity": sev,
                    "interactions": [dict(r) for r in rows],
                })
    pairs.sort(key=lambda p: -p["worst_risk"])
    return jsonify({
        "drugs": drugs, "unknown": unknown,
        "matrix": matrix, "pairs": pairs, "counts": counts,
        "n_pairs_checked": len(drugs) * (len(drugs) - 1) // 2,
    })


@bp.route("/api/drug/<path:name>")
def api_drug(name):
    canon = resolve_drug(name)
    if not canon:
        return jsonify({"error": "unknown drug"}), 404
    con = db()
    stat = con.execute("SELECT * FROM drugs WHERE name=?", (canon,)).fetchone()

    # category breakdown for this drug
    cats = con.execute(
        """SELECT category, COUNT(*) c FROM interactions
           WHERE drug1=? OR drug2=? GROUP BY category ORDER BY c DESC""",
        (canon, canon)).fetchall()
    # activity breakdown
    acts = con.execute(
        """SELECT activity, COUNT(*) c FROM interactions
           WHERE (drug1=? OR drug2=?) AND activity IS NOT NULL
           GROUP BY activity ORDER BY c DESC LIMIT 12""",
        (canon, canon)).fetchall()

    sev = request.args.get("sev")
    cat = request.args.get("cat")
    where = "(drug1=? OR drug2=?)"
    params = [canon, canon]
    if sev in ("Major", "Moderate", "Minor"):
        where += " AND severity=?"
        params.append(sev)
    if cat:
        where += " AND category=?"
        params.append(cat)

    rows = con.execute(
        f"""SELECT drug1, drug2, description, direction, category, activity,
                   subject, object, severity, risk
            FROM interactions WHERE {where}
            ORDER BY risk DESC, description LIMIT 400""", params).fetchall()

    def other(r):
        return r["drug2"] if r["drug1"] == canon else r["drug1"]

    return jsonify({
        "name": canon,
        "stats": dict(stat) if stat else {},
        "categories": [dict(c) for c in cats],
        "activities": [dict(a) for a in acts],
        "interactions": [{**dict(r), "partner": other(r)} for r in rows],
    })


@bp.route("/api/network/<path:name>")
def api_network(name):
    canon = resolve_drug(name)
    if not canon:
        return jsonify({"error": "unknown drug"}), 404
    limit = min(int(request.args.get("limit", 40)), 80)
    con = db()
    # strongest partners by worst interaction, then volume
    rows = con.execute(
        """SELECT CASE WHEN drug1=? THEN drug2 ELSE drug1 END partner,
                  MAX(risk) worst, COUNT(*) c
           FROM interactions WHERE drug1=? OR drug2=?
           GROUP BY partner ORDER BY worst DESC, c DESC LIMIT ?""",
        (canon, canon, canon, limit)).fetchall()
    sevname = {3: "Major", 2: "Moderate", 1: "Minor"}
    nodes = [{"id": canon, "root": True, "n": len(rows)}]
    links = []
    for r in rows:
        nodes.append({"id": r["partner"], "root": False,
                      "worst": sevname[r["worst"]], "c": r["c"]})
        links.append({"source": canon, "target": r["partner"],
                      "risk": r["worst"], "severity": sevname[r["worst"]],
                      "count": r["c"]})
    return jsonify({"nodes": nodes, "links": links})


@bp.route("/api/search")
def api_search():
    q = request.args.get("q", "").strip()
    sev = request.args.get("sev", "")
    cat = request.args.get("cat", "")
    direction = request.args.get("dir", "")
    page = max(int(request.args.get("page", 1)), 1)
    per = 40
    con = db()

    filt, params = [], []
    if sev in ("Major", "Moderate", "Minor"):
        filt.append("i.severity=?"); params.append(sev)
    if cat:
        filt.append("i.category=?"); params.append(cat)
    if direction in ("increase", "decrease", "neutral"):
        filt.append("i.direction=?"); params.append(direction)

    fq = fts_quote(q)
    if fq:
        base = """FROM fts JOIN interactions i ON i.id = fts.rowid
                  WHERE fts MATCH ?"""
        p = [fq] + params
    else:
        base = "FROM interactions i WHERE 1=1"
        p = params
    if filt:
        base += " AND " + " AND ".join(filt)

    total = con.execute(f"SELECT COUNT(*) c {base}", p).fetchone()["c"]
    rows = con.execute(
        f"""SELECT i.drug1, i.drug2, i.description, i.direction, i.category,
                   i.activity, i.severity, i.risk
            {base} ORDER BY i.risk DESC LIMIT ? OFFSET ?""",
        p + [per, (page - 1) * per]).fetchall()
    return jsonify({
        "total": total, "page": page, "per": per,
        "pages": (total + per - 1) // per,
        "results": [dict(r) for r in rows],
    })


@bp.errorhandler(404)
def not_found(_e):
    return render_template("ddi/404.html"), 404


@bp.errorhandler(Exception)
def handle_error(e):
    """Turn any uncaught error into a clear, diagnosable message.

    For /ddi/api/* callers (the JS pages), return JSON so the page stays alive
    and the browser console shows the cause. For page routes, return a short
    HTML explanation naming the likely fix, rather than a blank 500.
    """
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        return e  # 404 etc. handled normally

    log.exception("Interaxis error on %s", request.path)
    ok, msg = db_health()
    hint = "" if ok else f" Likely cause: {msg}"

    if request.path.startswith("/ddi/api/"):
        return jsonify({"error": str(e), "hint": hint.strip()}), 500

    return (
        "<div style='font-family:system-ui;max-width:640px;margin:60px auto;"
        "color:#333;line-height:1.5'>"
        "<h2>Interaxis hit an error</h2>"
        f"<p><code>{type(e).__name__}: {e}</code></p>"
        f"<p>{hint or 'See the terminal running app.py for the full traceback.'}</p>"
        "<p><a href='/ddi/'>← back to the DDI index</a></p></div>"
    ), 500



