#!/usr/bin/env bash
# Saves the Bureau of the Treasury's debt, deficit and interest-rate spreadsheets into seed/fiscal/btr/,
# from this Mac's normal connection (treasury.gov.ph may refuse GitHub's servers), then commits and pushes.
#   Cash operations: revenues, expenditures, interest payments, surplus/deficit, financing, debt service (1986 on)
#   National Government debt: outstanding debt and debt indicators (1986 on, latest month)
#   Government securities: Treasury bill and bond rates, outstanding securities, issuances (1990/2000 on)
# Takes every spreadsheet linked on the three BTr statistics pages, so new months are picked up without edits.
# Safe to run again. Usage:  cd ~/philippine-budget-explorer && bash fetch_fiscal_seeds.sh
set -euo pipefail
cd "$(dirname "$0")"
git pull -q --rebase origin main
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
DEST=seed/fiscal/btr
mkdir -p "$DEST"
# Files as listed on BTr's pages on 12 Dec 2026; the page scan below adds newer months when the pages can be read.
KNOWN=(
  https://www.treasury.gov.ph/wp-content/uploads/2026/05/COR_Summary_Annual_1986-2025_updated-GDP-7May2026.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/03/COR-Summary_Monthly_1986-2025-1.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/11/COR_Summary_Oct-2026.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/03/COR-Debt-Service_-Annual-1986-2025.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/03/COR-Debt-Service_Monthly_1986-2025.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/11/COR_Debt-Service_Oct-2026.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/03/COR-Financing_Annual_1986-2025-1.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/12/COR_Financing_Oct-2026_updated_01122026.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/03/COR-Expenditure_Annual_1986-2025.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/11/COR_Expenditures_Oct-2026.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/07/COR-Revenue-Annual_1986-2025_updated_07132026.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/11/COR_Revenue_Oct-2026.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/12/NG-Debt-web_October2026-version-1.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/12/OSDEBT_1993-2025_rev_12.1.2026.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/09/DEBT-STOCK-ANNUAL-1986-2025.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/12/Debt-Indicator-October-2026.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/06/Debt-Indicator-Annual-1986-2025.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/10/GS-Rates_Monthly-2000-Oct2026.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/05/GS-Rates_Annual-1990-2025.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/12/OS-GS-2000-Oct2026.xlsx
  https://www.treasury.gov.ph/wp-content/uploads/2026/12/OS-GS-ISSUANCES-2000-Oct2026.xlsx
)
PAGES=("https://www.treasury.gov.ph/?page_id=4221" "https://www.treasury.gov.ph/?page_id=12407" "https://www.treasury.gov.ph/?page_id=12658")
found=()
for p in "${PAGES[@]}"; do
  html=$(curl -sSL -A "$UA" -H "Accept: text/html" -w '\n%{http_code}' "$p" 2>&1 || true)
  code=$(echo "$html" | tail -1)
  links=$(echo "$html" | grep -Eio "(href|data-href|src)=[\"'][^\"']+\.xlsx?[\"']" | sed -E "s/^[a-z-]+=[\"']//I;s/[\"']$//;s/ /%20/g" | sort -u || true)
  echo "  page $p: HTTP $code, $(echo -n "$links" | grep -c . || true) spreadsheet links"
  for u in $links; do found+=("$u"); done
done
# BTr's pages build their links in the browser, so also try next months' usual file names (uploaded the month after)
guess=()
for back in 0 1 2; do
  ym=$(date -v-"$back"m +%Y-%m 2>/dev/null || date -d "-$back month" +%Y-%m)
  Y=${ym%-*}; M=${ym#*-}
  mon=$(date -j -f %Y-%m-%d "$Y-$M-15" +%b 2>/dev/null || date -d "$Y-$M-15" +%b)
  month=$(date -j -f %Y-%m-%d "$Y-$M-15" +%B 2>/dev/null || date -d "$Y-$M-15" +%B)
  for up in 0 1; do
    uy=$(date -j -v+"$up"m -f %Y-%m-%d "$Y-$M-15" +%Y/%m 2>/dev/null || date -d "$Y-$M-15 +$up month" +%Y/%m)
    B="https://www.treasury.gov.ph/wp-content/uploads/$uy"
    guess+=("$B/COR_Summary_$mon-$Y.xlsx" "$B/COR_Debt-Service_$mon-$Y.xlsx" "$B/COR_Financing_$mon-$Y.xlsx"
            "$B/NG-Debt-web_$month$Y.xlsx" "$B/NG-Debt-web_$month$Y-version-1.xlsx" "$B/Debt-Indicator-$month-$Y.xlsx"
            "$B/GS-Rates_Monthly-2000-$mon$Y.xlsx")
  done
done
n=0; bad=0
for u in "${guess[@]}"; do
  f="$DEST/$(basename "$u")"
  [[ -s "$f" ]] && continue
  code=$(curl -sSL -A "$UA" -o "$f.part" -w '%{http_code}' "$u" 2>/dev/null || echo 000)
  if [[ "$code" == 200 && "$(head -c 2 "$f.part")" == "PK" ]]; then mv "$f.part" "$f"; n=$((n+1)); echo "  saved (new month) $(basename "$f")"; else rm -f "$f.part"; fi
done
for u in "${KNOWN[@]}" "${found[@]+"${found[@]}"}"; do
  [[ "$u" == http* ]] || u="https://www.treasury.gov.ph$u"
  f="$DEST/$(basename "$u" | sed 's/%20/_/g')"
  [[ -s "$f" ]] && continue
  code=$(curl -sSL -A "$UA" --retry 2 -o "$f.part" -w '%{http_code}' "$u" 2>/dev/null || echo 000)
  if [[ "$code" == 200 ]] && [[ "$(head -c 2 "$f.part")" == "PK" ]]; then
    mv "$f.part" "$f"; n=$((n+1)); echo "  saved $(basename "$f")"
  else
    echo "  failed (HTTP $code, starts with: $(head -c 40 "$f.part" 2>/dev/null | tr -cd '[:print:]')): $(basename "$u")"; rm -f "$f.part"; bad=$((bad+1))
  fi
done
echo "Saved $n new files ($bad failed); $(ls "$DEST" | wc -l | tr -d ' ') in $DEST"
if [[ -n "$(git status --porcelain seed)" ]]; then
  git add seed
  git -c user.name="Yobie Benjamin" -c user.email="35911704+YobieBenjamin@users.noreply.github.com" -c commit.gpgsign=false \
    commit -q -m "Seed: Bureau of the Treasury debt, deficit and interest-rate spreadsheets"
  git push -q origin main && echo "Pushed."
fi
