# Philippine Budget Explorer

**Search it:** https://yobiebenjamin.github.io/philippine-budget-explorer/

Yobie Benjamin | yobie AT ieee DOT org | [linkedin.com/in/yobie](https://www.linkedin.com/in/yobie)

The companion to the [Federal Budget Explorer](https://yobiebenjamin.github.io/federal-budget-explorer/), built the same way for the Republic of the Philippines.

## Contents

1. [What it is and who it's for](#what-it-is-and-who-its-for)
2. [What's in the data](#whats-in-the-data)
3. [What Congress changed](#what-congress-changed)
4. [Who proposed it](#who-proposed-it)
5. [Sources and checks](#sources-and-checks)
6. [Running it yourself](#running-it-yourself)
7. [Integrity](#integrity)
8. [Known problems, limitations and risks](#known-problems-limitations-and-risks)
9. [License and citation](#license-and-citation)

## What it is and who it's for

One search box for the national budget of the Philippines. Type a program, agency, project, place or code
("flood control", "4Ps", "PhilHealth", "Bulacan", "320101104029000") and see every matching line of:

- **the General Appropriations Act (GAA)**, the budget law as enacted, and
- **the National Expenditure Program (NEP)**, the President's proposal to Congress,

with each line's amount, its split by expense class (Personnel Services, MOOE, Financial Expenses, Capital
Outlays), its region and operating unit, how it compares with the other document, and its history.

Also on the page: departments and agencies with their history since FY2015, what Congress changed each
year, senators' recorded amendments, a glossary, CSV export and shareable links. It is meant for reporters,
researchers, students, legislative staff and citizens. **It is an independent research tool, not an official
source**: every figure is from DBM's own files, and each edition links to the file it came from.

## What's in the data

| Fiscal year | Proposed (NEP) | Enacted (GAA) |
|---|---|---|
| FY2015 | not machine-readable | PDF only (the archive is read if DBM adds a spreadsheet) |
| FY2016–FY2018 | not published as spreadsheets | DBM spreadsheets (per department / per agency / one file) |
| FY2019 | not published as spreadsheets | PDF only |
| FY2020–FY2025 | DBM spreadsheets (via DBM or the BetterGov.PH open copy) | DBM spreadsheets (via DBM or the BetterGov.PH open copy) |
| FY2026 | DBM spreadsheet | `FY2026-GAA-Byobject.xlsx` (R.A. No. 12314) |
| FY2027 | `NEP-FY2027.xlsx` (before Congress) | added automatically when DBM publishes it |

Every year is listed in [`results/REPORT.md`](results/REPORT.md) with the source used, the checks it passed,
and, for years left out, why. Amounts are DBM's, in thousand pesos, shown on the site as pesos. They are
appropriations (the most that may be committed), not actual spending, and exclude unprogrammed
appropriations. Automatic appropriations (debt interest, the National Tax Allotment, the Bangsamoro block
grant) and special purpose funds are included, as in the GAA total.

## What Congress changed

For every year with both documents, each GAA line is compared with the NEP:

- **Added**: in the GAA but not in the NEP. **Removed**: in the NEP but not in the GAA.
- **Increased / Cut**: in both, with a different amount.

The NEP spreadsheet lists some agencies (notably DPWH) as a few dozen lump-sum programs that the GAA then
splits into tens of thousands of named projects. Comparing those line by line would call every project
"added by Congress". So for each agency the build picks the most detailed level at which both documents list
the same items: line by line where they match (≥80% of the money on both sides), otherwise by PAP-code
prefix (11, 9, 7, 5 or 3 digits, ≥85% coverage), otherwise the agency total. The site says when a line is
compared as part of a program. The added, increased, cut and removed amounts always add up exactly to
enacted minus proposed (`tests/test_output.py` fails the build if they do not).

"Added by Congress" says what changed, not who changed it: Congress passes the budget as a whole.

## Who proposed it

A legislator is named only where an **official record** names them:

- The **Senate** records each senator's floor amendments in the Senate Journal ("PROPOSED AMENDMENTS OF
  SENATOR …") and publishes the amendments carried in the law on its
  [Budget Transparency Portal](https://budget-transparency-portal.senate.gov.ph/public/documents).
  `pipeline/extract_amendments.py` reads the documents listed in [`amendments/sources.json`](amendments/sources.json)
  into `amendments/extracted/`, one row per amendment that names an amount: senator, agency, amount, action
  (approved, withdrawn…) and page. These rows are labelled on the site as **read by machine**. A person
  confirms a row by copying it to [`amendments/curated.csv`](amendments/curated.csv) with `reviewed = yes`.
- The **House of Representatives** does not publish its members' individual amendments, so House changes
  appear only as changes, without names. A district's representative is never presented as the author of a
  project in that district: no official record says so. Unofficial leaks are not used.

## Debt, deficits and interest

From the Bureau of the Treasury (BTr), which does the government's borrowing (`pipeline/fiscal.py`, files in
`seed/fiscal/btr/`, saved by `fetch_fiscal_seeds.sh`):

- **Interest paid** each year, domestic and external, and the year to date (cash operations and debt service),
  next to **interest budgeted** in the General Appropriations Act (its "Debt Interest Payments" line).
- **Deficit** each year (revenue − spending) and how it was financed, at home and abroad.
- **Outstanding debt** at each year end and for the latest month (actual debt, excluding guarantees).
- **Average interest rate on the debt**, calculated here as interest paid ÷ the average of the debt at the start and
  end of the year. BTr does not publish this rate; the site labels it as calculated.
- **Auction rates** on new Treasury bills (91, 364 days) and 10-year bonds, by year and by month.

Checks: revenue − spending = deficit (within ₱2 million) every year; interest agrees between the cash-operations
summary and the debt-service file; domestic + external = total. If a check fails, the section is left out and
the budget explorer is published without it.

## Sources and checks

`pipeline/sources.json` lists every source. For each year the build tries, in order: a copy in `seed/`
(saved by `setup_on_mac.sh` from a normal connection, in case DBM refuses GitHub's servers), the DBM
download (direct file, or the spreadsheet links on DBM's page for the year), and the
[BetterGov.PH open copy](https://github.com/bettergovph/open-budget-data) (CC0) of the same DBM files.
A source is used only if:

1. its line items add up exactly to the file's own grand-total row, when it has one;
2. they are within 2% of the headline total of the law (`pipeline/official_totals.json`);
3. it covers at least 20 agencies.

Otherwise the next source is tried; if none passes, the year is left out and the report says why (for
example, the BetterGov copy of the FY2020 GAA is incomplete and is rejected at −38% of the law's total).
Readers find the header row by DBM's UACS column names; a file in an unknown layout is reported with the
headers it has, not guessed at.

## Running it yourself

```bash
./run.sh              # download, build into output/, check, publish to results/, rebuild the static pages
./run.sh --offline    # rebuild from seed/ and data/raw/ only
./run.sh --selftest   # offline tests: readers, checks, NEP-vs-GAA alignment, amendments, search engine
```

Python 3.10+ and (for the search tests) Node.js. The weekly GitHub Actions build
(`.github/workflows/build.yml`) does the same and publishes. A new GAA or NEP is picked up from DBM's
page for that year without a code change. No database is needed: the site is static files.

## Integrity

- Static site; no server, cookies, analytics or third-party scripts. A Content-Security-Policy limits
  scripts and data to the site itself. Every string from the data is escaped; CSV exports neutralise
  spreadsheet formulas.
- Published files are built by GitHub Actions, listed in `results/SHA256SUMS` and signed with a
  build-provenance attestation: `gh attestation verify results/meta.json --repo YobieBenjamin/philippine-budget-explorer`.
- Only the owner can change the repository. Report problems as described in [SECURITY.md](SECURITY.md).

## Known problems, limitations and risks

- **FY2015 and FY2019** are published by DBM as PDF only; they appear in the history as gaps until a
  spreadsheet is available. **FY2016–FY2019 NEPs** are not available as spreadsheets, so Congress's changes
  start with FY2020.
- **Code changes between NEP and GAA**: if DBM renumbered a line between the two documents and also renamed
  it, it shows as one removed and one added line. Same-name lines within an agency are matched.
- **Group comparisons** are by PAP-code prefix; a project moved between programs by Congress shows as a
  change in both programs.
- **Line history** before FY2020 is matched by agency and name (PAP codes changed with PREXC in FY2020).
- **Machine-read amendments** can misread a page (wrong agency, an amount in a sentence about something
  else). They are labelled, linked to the page, and kept separate from checked rows.
- Appropriations are not spending; releases, obligations and disbursements differ.

## License and citation

Code: MIT ([LICENSE](LICENSE)). Data: Philippine government budget data as published by DBM, with this
project's derived files dedicated to the public domain (CC0). See [CITATION.cff](CITATION.cff).

## The budget bill in Congress

While a year's budget is still a bill, the explorer shows the House version and the Senate version side by side,
agency by agency, for new programmed appropriations only (not the whole budget). `pipeline/congress_versions.py`
reads the official PDFs saved in `seed/congress/<year>/` and publishes a row only if three checks pass:

1. the Senate Committee on Finance's General Summary adds up (agencies to departments, departments to the
   Senate's totals, House + change = Senate on the row);
2. the House amount is printed in the House bill itself as that item's total new appropriations;
3. the Senate's change is printed with the House and Senate amounts in the Senate's line-by-line amendments, or,
   for an item the Senate did not change, the House amount is also printed in the Finance Committee's report.

A total is published only if it is printed in at least three of the documents. Nothing else is added: no
comparison with the President's proposal, no dates or stages, no names (the Senate's documents do not name the
senator behind each change). Requires `pdftotext` (poppler-utils).
