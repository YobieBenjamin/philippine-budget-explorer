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
PAGES=("https://www.treasury.gov.ph/?page_id=4221"    # National Government Cash Operations
       "https://www.treasury.gov.ph/?page_id=12407"   # National Government Debt
       "https://www.treasury.gov.ph/?page_id=12658")  # Government Securities
n=0; bad=0
for p in "${PAGES[@]}"; do
  for u in $(curl -fsSL -A "$UA" "$p" 2>/dev/null | grep -Eio 'href="[^"]+\.xlsx?"' | sed -E 's/^href="//I;s/"$//;s/ /%20/g' | sort -u); do
    f="$DEST/$(basename "$u" | sed 's/%20/_/g')"
    [[ -s "$f" ]] && continue
    if curl -fsSL -A "$UA" --retry 2 -o "$f.part" "$u" 2>/dev/null && head -c 2 "$f.part" | grep -q "PK\|$(printf '\xd0')"; then
      mv "$f.part" "$f"; n=$((n+1)); echo "  saved $(basename "$f")"
    else rm -f "$f.part"; bad=$((bad+1)); fi
  done
done
echo "Saved $n new files ($bad failed); $(ls "$DEST" | wc -l | tr -d ' ') in $DEST"
if [[ -n "$(git status --porcelain seed)" ]]; then
  git add seed
  git -c user.name="Yobie Benjamin" -c user.email="35911704+YobieBenjamin@users.noreply.github.com" -c commit.gpgsign=false \
    commit -q -m "Seed: Bureau of the Treasury debt, deficit and interest-rate spreadsheets"
  git push -q origin main && echo "Pushed."
fi
