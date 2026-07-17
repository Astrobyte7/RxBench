#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# namespace_ddi.sh — make the Interaxis / DDI frontend work mounted under /ddi
# inside RxBench. The tool was written to run at the site root, so every URL it
# builds — Jinja url_for() endpoints, request.endpoint comparisons, static
# filenames, and hard-coded paths in JS — has to be pointed at the pharmadd
# blueprint and the /ddi prefix.
#
# Run ONCE from the project root after placing your files:
#     templates -> templates/ddi/     (base.html, index.html, checker.html, ...)
#     css/ js/  -> static/ddi/css, static/ddi/js
#
#     bash namespace_ddi.sh
# ---------------------------------------------------------------------------
set -euo pipefail
cd "$(dirname "$0")"

T=templates/ddi
S=static/ddi

if ! ls "$T"/*.html >/dev/null 2>&1; then
  echo "!! No .html files found in $T -- put your templates there first."; exit 1
fi

echo ">> Backing up templates to $T/.orig/"
mkdir -p "$T/.orig" && cp "$T"/*.html "$T/.orig/" 2>/dev/null || true

# The blueprint view-function names in suite/pharmadd.py:
ENDPOINTS='index|checker|drug_page|explore|search_page|about|api_stats|api_autocomplete|api_random_pair|api_pair|api_check|api_drug|api_network|api_search'

echo ">> Rewriting Jinja url_for() endpoints -> pharmadd.*"
sed -i -E "s/url_for\((['\"])(${ENDPOINTS})\1/url_for(\1pharmadd.\2\1/g" "$T"/*.html

echo ">> Rewriting template inheritance paths -> ddi/ subfolder"
# {% extends "base.html" %} / {% include "x.html" %} live under ddi/ now.
# Only prefix bare names (no slash) so an already-namespaced path isn't doubled.
sed -i -E "s/(\{%[- ]*extends[ ]+)(['\"])([A-Za-z0-9_.-]+\.html)\2/\1\2ddi\/\3\2/g" "$T"/*.html
sed -i -E "s/(\{%[- ]*include[ ]+)(['\"])([A-Za-z0-9_.-]+\.html)\2/\1\2ddi\/\3\2/g" "$T"/*.html

echo ">> Rewriting request.endpoint comparisons -> 'pharmadd.*'"
sed -i -E "s/(request\.endpoint *== *)(['\"])(${ENDPOINTS})\2/\1\2pharmadd.\3\2/g" "$T"/*.html

echo ">> Repointing static filenames into the ddi/ subfolder"
sed -i -E "s/(url_for\((['\"])static\2, *filename=(['\"]))/\1ddi\//g" "$T"/*.html

echo ">> Rewriting hard-coded /api/... paths (templates + static JS)"
sed -i -E "s#(['\"\`])/api/#\1/ddi/api/#g" "$T"/*.html
[ -n "$(ls "$S"/js/*.js 2>/dev/null || true)" ] && sed -i -E "s#(['\"\`])/api/#\1/ddi/api/#g" "$S"/js/*.js || true

echo ">> Rewriting hard-coded page links (/checker, /drug/, /explore, /search, /about)"
for route in checker explore search about drug; do
  sed -i -E "s#(href=['\"])/${route}#\1/ddi/${route}#g" "$T"/*.html
  sed -i -E "s#(['\"\`])/${route}([/?\"'\`])#\1/ddi/${route}\2#g" "$T"/*.html
  [ -n "$(ls "$S"/js/*.js 2>/dev/null || true)" ] && \
    sed -i -E "s#(['\"\`])/${route}([/?\"'\`])#\1/ddi/${route}\2#g" "$S"/js/*.js || true
done

echo ""
echo ">> Done. Verifying no bare url_for endpoints remain..."
if grep -rn "url_for(" "$T"/ | grep -vE "pharmadd\.|filename=(['\"])ddi/" ; then
  echo "   ^^ These still look un-namespaced -- check them."
else
  echo "   clean -- every url_for is pharmadd.* or a ddi/ static path."
fi

echo ""
echo ">> Next:"
echo "   1. Add the RxBench back-badge before </body> in $T/index.html"
echo "   2. Delete the _PUT_YOUR_*_HERE.txt placeholders."
echo "   3. python app.py   ->   open http://127.0.0.1:5000/ddi/"
echo "   (Originals are in $T/.orig/ if you need to revert.)"
