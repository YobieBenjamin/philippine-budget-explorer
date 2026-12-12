#!/usr/bin/env bash
# Adds the DBM files the first setup could not save, from this Mac's normal connection:
#   - FY2017: the defense agencies (Air Force, Navy, AFP General Headquarters…) missing from the first download
#   - FY2018 and FY2020: spreadsheets over GitHub's 100 MB file limit, saved here as zip files (the build reads zips)
# Then commits them and pushes, which starts a rebuild. Safe to run again.
# Usage:  cd ~/philippine-budget-explorer && bash fetch_missing_seeds.sh
set -euo pipefail
cd "$(dirname "$0")"
git pull -q --rebase origin main
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
B=https://www.dbm.gov.ph/wp-content/uploads
MAXB=$((95*1024*1024))
get() {  # get URL DEST: keeps only real spreadsheets
  local url="$1" dest="$2"
  [[ -s "$dest" ]] && return 0
  mkdir -p "$(dirname "$dest")"
  curl -fsSL -A "$UA" --retry 2 -o "$dest.part" "$url" 2>/dev/null || { rm -f "$dest.part"; return 1; }
  case "$(head -c 4 "$dest.part" | od -An -tx1 | tr -d ' \n')" in 504b*|d0cf11e0) ;; *) rm -f "$dest.part"; return 1;; esac
  mv "$dest.part" "$dest"
}

echo "FY2017 defense agencies:"
urls=$( { for L in H I J K L M N; do echo "$B/GAA/GAA2017/TechGAAExcel/DND/$L.xls"; done
          curl -fsSL -A "$UA" "https://www.dbm.gov.ph/index.php/budget-documents-archives?view=article&id=2108&catid=308" 2>/dev/null \
            | grep -Eio 'href="[^"]*TechGAAExcel/DND/[^"]+\.xlsx?"' | sed -E 's/^href="//I;s/"$//;s/ /%20/g;s#^/#https://www.dbm.gov.ph/#'; } | sort -u )
for u in $urls; do
  name="GAA_GAA2017_TechGAAExcel_DND_$(basename "$u" | sed 's/%20/_20/g')"
  [[ -s "seed/gaa/2017/$name" ]] && continue
  get "$u" "seed/gaa/2017/$name" && echo "  saved $(basename "$u")" || true
done

big() {  # big URL NAME DIR: download, zip, keep if the zip fits on GitHub
  local url="$1" name="$2" dir="$3" tmp
  [[ -s "$dir/$name.zip" ]] && { echo "  $name.zip already saved"; return 0; }
  tmp=$(mktemp -d)
  echo "  downloading $name (large, a few minutes)…"
  if get "$url" "$tmp/$name"; then
    (cd "$tmp" && zip -q -9 "$name.zip" "$name")
    if (( $(stat -f%z "$tmp/$name.zip") < MAXB )); then mkdir -p "$dir"; mv "$tmp/$name.zip" "$dir/"; echo "  saved $name.zip ($(du -h "$dir/$name.zip" | cut -f1))"
    else echo "  $name is still over 95 MB zipped; left out"; fi
  else echo "  $name: download failed"; fi
  rm -rf "$tmp"
}
echo "FY2018 and FY2020 (zipped):"
big "$B/GAA/GAA2018/GAA2018.xls" GAA2018.xls seed/gaa/2018
big "$B/GAA/GAA2020/2020-GAA.xls" 2020-GAA.xls seed/gaa/2020

if [[ -n "$(git status --porcelain seed)" ]]; then
  git add seed
  git -c user.name="Yobie Benjamin" -c user.email="35911704+YobieBenjamin@users.noreply.github.com" -c commit.gpgsign=false \
    commit -q -m "Seed: FY2017 defense agencies, FY2018 and FY2020 (zipped)"
  git push -q origin main && echo "Pushed. The rebuild starts now: https://github.com/YobieBenjamin/philippine-budget-explorer/actions"
else
  echo "Nothing new to add."
fi
