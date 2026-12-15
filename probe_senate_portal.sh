#!/usr/bin/env bash
# Saves the Senate Budget Transparency Portal's FY2027 documents page and the scripts it loads, so the explorer's
# reader can be written against the portal's real file list (the page builds that list in the browser).
# Saves to seed/senate/probe/, commits and pushes. Safe to run again.
# Usage:  cd ~/philippine-budget-explorer && bash probe_senate_portal.sh
set -euo pipefail
cd "$(dirname "$0")"
git pull -q --rebase origin main
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
BASE="https://budget-transparency-portal.senate.gov.ph"
OUT=seed/senate/probe
mkdir -p "$OUT"
JAR=$(mktemp)
for path in "/public/Documents?gaa_year=2027" "/public/documents" "/"; do
  f="$OUT/page_$(echo "$path" | tr -c 'A-Za-z0-9' '_').html"
  code=$(curl -sSL -A "$UA" -c "$JAR" -b "$JAR" -o "$f" -w '%{http_code}' "$BASE$path" || echo 000)
  echo "  $path: HTTP $code, $(wc -c < "$f" | tr -d ' ') bytes"
done
# every script the pages load (same site only)
for s in $(cat "$OUT"/page_*.html | grep -Eio '<script[^>]+src="[^"]+"' | sed -E 's/.*src="//I;s/"$//' | sort -u); do
  case "$s" in http*) u="$s";; //*) u="https:$s";; /*) u="$BASE$s";; *) u="$BASE/public/$s";; esac
  [[ "$u" == "$BASE"* ]] || continue
  f="$OUT/js_$(basename "${s%%\?*}")"
  curl -sSL -A "$UA" -b "$JAR" -o "$f" "$u" && echo "  script $(basename "$f"): $(wc -c < "$f" | tr -d ' ') bytes" || true
done
# likely data endpoints named in the page or its scripts: try them with the session cookie
for ep in $(cat "$OUT"/page_*.html "$OUT"/js_* 2>/dev/null | grep -Eo "[\"'](/[A-Za-z0-9_/-]*(api|Api|API|Document|document|File|file|Folder|folder)[A-Za-z0-9_/-]*)[\"']" | tr -d "\"'" | sort -u | head -40); do
  f="$OUT/ep_$(echo "$ep" | tr -c 'A-Za-z0-9' '_').txt"
  code=$(curl -sSL -A "$UA" -b "$JAR" -H "X-Requested-With: XMLHttpRequest" -o "$f" -w '%{http_code}' "$BASE$ep?gaa_year=2027" || echo 000)
  echo "  endpoint $ep: HTTP $code, $(wc -c < "$f" | tr -d ' ') bytes"
done
rm -f "$JAR"
git add "$OUT"
if ! git diff --cached --quiet; then
  git -c user.name="Yobie Benjamin" -c user.email="35911704+YobieBenjamin@users.noreply.github.com" -c commit.gpgsign=false \
    commit -q -m "Probe of the Senate Budget Transparency Portal (FY2027 documents page)"
  git push -q origin main && echo "Pushed."
fi
