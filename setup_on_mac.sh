#!/usr/bin/env bash
# One-time setup, run on your Mac:
#   1. creates github.com/YobieBenjamin/philippine-budget-explorer and pushes the code and the first index
#   2. saves seed copies of the DBM budget spreadsheets and the Senate amendment records from this Mac's
#      normal connection (GitHub's build servers may be refused by dbm.gov.ph / senate.gov.ph)
#   3. turns on GitHub Pages and starts the first full build (adds FY2026 GAA, FY2027 NEP and the older years)
#   4. once the site answers, merges the yobie.com "featured project" card (branch philippine-budget-explorer
#      of YobieBenjamin/yobie-site), which publishes it on yobie.com
# Usage:  bash ~/Downloads/setup_philippine_budget.sh
set -euo pipefail
OWNER=YobieBenjamin; REPO=philippine-budget-explorer
DL="$HOME/Downloads"
BUNDLE="${1:-$DL/philippine-budget-explorer.bundle}"
SITE="https://yobiebenjamin.github.io/$REPO/"
[[ -f "$BUNDLE" ]] || { echo "Can't find $BUNDLE — download philippine-budget-explorer.bundle to Downloads first."; exit 1; }

if ! command -v gh >/dev/null 2>&1; then
  command -v brew >/dev/null 2>&1 || { echo "Homebrew is needed to install the GitHub CLI: https://brew.sh"; exit 1; }
  brew install gh
fi
gh auth status >/dev/null 2>&1 || gh auth login --hostname github.com --git-protocol https --web
gh auth setup-git >/dev/null 2>&1 || true

DIR="$HOME/$REPO"
[[ -d "$DIR/.git" ]] || git clone -q -b main "$BUNDLE" "$DIR"
cd "$DIR"
git remote remove origin 2>/dev/null || true

# --- seed copies of the source files ----------------------------------------------------------------
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
MAXB=$((95*1024*1024))   # GitHub refuses files over 100 MB; bigger ones are left for the build to download
get() {  # get URL DEST -> keeps only real spreadsheets / zips / PDFs
  local url="$1" dest="$2"
  [[ -s "$dest" || -s "$dest.zip" ]] && return 0
  mkdir -p "$(dirname "$dest")"
  curl -fsSL -A "$UA" --retry 2 -o "$dest.part" "$url" 2>/dev/null || { rm -f "$dest.part"; return 1; }
  local magic; magic=$(head -c 4 "$dest.part" | od -An -tx1 | tr -d " \n")
  case "$magic" in 504b*|d0cf11e0|25504446) ;; *) rm -f "$dest.part"; return 1;; esac
  if (( $(stat -f%z "$dest.part") > MAXB )); then  # too big for GitHub: keep it zipped (the build reads zips)
    mv "$dest.part" "$dest" && (cd "$(dirname "$dest")" && zip -q -9 -m "$(basename "$dest").zip" "$(basename "$dest")")
    if (( $(stat -f%z "$dest.zip") > MAXB )); then echo "  (skipped, over 95 MB even zipped: $url)"; rm -f "$dest.zip"; return 1; fi
    return 0
  fi
  mv "$dest.part" "$dest"
}
links() {  # links PAGE_URL PATTERN -> spreadsheet links on a DBM page
  curl -fsSL -A "$UA" "$1" 2>/dev/null | grep -Eo 'href="[^"]+\.(xlsx|xls)"' | sed -E 's/^href="//;s/"$//' \
    | sed -E 's#^/#https://www.dbm.gov.ph/#' | sed 's/ /%20/g' | grep -F "$2" | sort -u || true
}
name_of() { echo "$1" | sed -E 's#.*/wp-content/uploads/##' | tr -c 'A-Za-z0-9._\n-' '_' | tail -c 120; }

echo "Saving seed copies of the DBM budget files (a few minutes)…"
B=https://www.dbm.gov.ph/wp-content/uploads
get "$B/GAA/GAA2026/FY2026-GAA-Byobject.xlsx" seed/gaa/2026/FY2026-GAA-Byobject.xlsx && echo "  GAA 2026" || echo "  GAA 2026: not saved"
get "$B/NEP2027/NEP-FY2027.xlsx" seed/nep/2027/NEP-FY2027.xlsx && echo "  NEP 2027" || echo "  NEP 2027: not saved"
get "$B/GAA/GAA2018/GAA2018.xls" seed/gaa/2018/GAA2018.xls && echo "  GAA 2018" || echo "  GAA 2018: not saved"
get "$B/GAA/Archived/GAA2015.zip" seed/gaa/2015/GAA2015.zip && echo "  GAA 2015 (archive)" || echo "  GAA 2015: not saved"
n=0; for u in $(links "https://www.dbm.gov.ph/index.php/budget-documents-archives?view=article&id=2103&catid=308" "GAA2016/UACS/Excel/"); do get "$u" "seed/gaa/2016/$(name_of "$u")" && n=$((n+1)) || true; done; echo "  GAA 2016: $n files"
n=0; for u in $(links "https://www.dbm.gov.ph/index.php/budget-documents-archives?view=article&id=2108&catid=308" "GAA2017/TechGAAExcel/"); do get "$u" "seed/gaa/2017/$(name_of "$u")" && n=$((n+1)) || true; done; echo "  GAA 2017: $n files"
for Y in 2020 2021 2022 2023 2024 2025; do
  P="https://www.dbm.gov.ph/index.php/$Y/general-appropriations-act-gaa-fy-$Y"; [[ $Y == 2022 ]] && P="https://www.dbm.gov.ph/index.php/2022/general-appropriations-act-fy-2022"
  n=0; for u in $(links "$P" "$Y"); do get "$u" "seed/gaa/$Y/$(name_of "$u")" && n=$((n+1)) || true; done; echo "  GAA $Y: $n files"
done
echo "Saving the Senate amendment records…"
python3 - <<'PY'
import hashlib, json, subprocess, os
src = json.load(open("amendments/sources.json"))
for d in src["documents"]:
    h = hashlib.sha256(d["url"].encode()).hexdigest()[:10]
    dest = f"seed/amendments/{h}.pdf"
    if os.path.exists(dest): continue
    os.makedirs("seed/amendments", exist_ok=True)
    r = subprocess.run(["curl", "-fsSL", "-A", "Mozilla/5.0", "-o", dest, d["url"]])
    ok = r.returncode == 0 and open(dest, "rb").read(4) == b"%PDF"
    if not ok and os.path.exists(dest): os.remove(dest)
    print("  " + ("saved " if ok else "not saved ") + d["title"])
PY
if [[ -n "$(git status --porcelain seed)" ]]; then
  git add seed && git -c user.name="Yobie Benjamin" -c user.email="35911704+YobieBenjamin@users.noreply.github.com" -c commit.gpgsign=false \
    commit -q -m "Seed copies of the DBM budget files and Senate amendment records"
fi

# --- create the repo, push (starts the first build), turn on Pages -----------------------------------
if ! gh repo view "$OWNER/$REPO" >/dev/null 2>&1; then
  gh repo create "$OWNER/$REPO" --public \
    --description "One search box for the Philippine national budget: every GAA and NEP line, what Congress added and cut, and who proposed it where the Senate record says so" \
    --homepage "$SITE"
fi
git remote add origin "https://github.com/$OWNER/$REPO.git"
if git ls-remote --exit-code origin main >/dev/null 2>&1; then git pull -q --rebase origin main; fi
git push -u origin main
gh api -X POST "repos/$OWNER/$REPO/pages" -f "source[branch]=main" -f "source[path]=/" >/dev/null 2>&1 \
  || gh api -X PUT "repos/$OWNER/$REPO/pages" -f "source[branch]=main" -f "source[path]=/" >/dev/null 2>&1 || true
gh api -X PUT "repos/$OWNER/$REPO/private-vulnerability-reporting" >/dev/null 2>&1 || true
gh repo edit "$OWNER/$REPO" --enable-wiki=false --enable-projects=false >/dev/null 2>&1 || true
sleep 10
gh workflow run build.yml -R "$OWNER/$REPO" >/dev/null 2>&1 || true

# --- wait for the site, then publish the yobie.com card ----------------------------------------------
echo "Waiting for $SITE to come up (up to 15 minutes)…"
up=0
for i in $(seq 1 90); do
  if curl -fsS -o /dev/null "$SITE" && curl -fsS -o /dev/null "${SITE}results/meta.json"; then up=1; break; fi
  sleep 10
done
if [[ $up == 1 ]]; then
  if gh api "repos/$OWNER/yobie-site/branches/philippine-budget-explorer" >/dev/null 2>&1; then
    gh api -X POST "repos/$OWNER/yobie-site/merges" -f base=main -f head=philippine-budget-explorer \
      -f commit_message="Feature the Philippine Budget Explorer" >/dev/null && echo "yobie.com: featured project card merged (live in about a minute)." \
      || echo "yobie.com: the card could not be merged automatically; merge branch philippine-budget-explorer in yobie-site."
  fi
else
  echo "The site is not answering yet; yobie.com was left unchanged. Re-run this script later to finish."
fi

echo
echo "Repo:   https://github.com/$OWNER/$REPO"
echo "Build:  https://github.com/$OWNER/$REPO/actions  (the full build with all years takes 10–20 minutes)"
echo "Site:   $SITE"
