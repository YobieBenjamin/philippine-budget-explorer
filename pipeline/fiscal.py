#!/usr/bin/env python3
"""Debt, deficit and interest: read the Bureau of the Treasury's spreadsheets into results/fiscal.json.

  python3 pipeline/fiscal.py [results_dir]      (run after build.py; reads seed/fiscal/btr/)

Sources (all Bureau of the Treasury, in million pesos; saved by fetch_fiscal_seeds.sh):
  COR_Summary_Annual*        cash operations by year: revenues, expenditures, interest payments, surplus/deficit,
                             financing, GDP
  COR*Debt-Service*Annual*   interest payments (domestic / external) and amortization by year
  DEBT-STOCK-ANNUAL*         National Government outstanding debt at year end (actual, excluding guarantees)
  GS-Rates_Annual* / _Monthly*  weighted average rates on Treasury bills and bonds at auction
  COR_Summary_<Mon>-<year>*  the current year to date;  NG-Debt-web_<Month><year>*  the latest month's debt

Computed here, and labelled as computed on the site: the average interest rate on the debt
(interest paid in a year / average of the debt at the start and end of that year).

Checks (a failure leaves fiscal.json out and is reported; the budget explorer is unaffected):
  revenues − expenditures = surplus/deficit (within ₱2 million) each year;
  domestic + external interest = total interest in the debt-service file, and = interest in the summary;
  the debt at each year end is positive and the average rate is between 0.5% and 20%.
"""
import datetime, glob, hashlib, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "seed" / "fiscal" / "btr"
FIRST = 2010
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
BTR = "https://www.treasury.gov.ph/"
PAGES = {"cor": BTR + "?page_id=4221", "debt": BTR + "?page_id=12407", "gs": BTR + "?page_id=12658"}


def num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace(",", "").strip()
    if s in ("", "-", "—"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def sheets(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            yield ws.title, [list(r) for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def header(rows, kind):
    """(row index, {column: key}) for the first row with at least 3 year (kind='year') or month cells."""
    for i, r in enumerate(rows[:20]):
        cols = {}
        for j, c in enumerate(r):
            s = str(c).strip().lower() if c is not None else ""
            if kind == "year" and re.fullmatch(r"(19|20)\d\d(\.0)?", s):
                cols[j] = int(float(s))
            elif kind == "month" and s[:3] in MONTHS:
                cols[j] = MONTHS.index(s[:3]) + 1
            elif kind == "month" and s == "total":
                cols[j] = "total"
        if len([k for k in cols.values() if k != "total"]) >= 3:
            return i, cols
    return None, {}


def table(rows, kind="year"):
    """[(label, {key: value})] for every labelled row under the header."""
    h, cols = header(rows, kind)
    if h is None:
        return []
    first = min(cols)
    out = []
    for r in rows[h + 1:]:
        label = next((str(c).strip() for c in r[:first] if c not in (None, "") and num(c) is None), "")
        vals = {cols[j]: num(r[j]) for j in cols if j < len(r) and num(r[j]) is not None}
        if label or vals:
            out.append((label, vals))
    return out


def find(tab, pattern, after=None, start=0):
    """First row whose label matches pattern (regex on the label with spaces removed, lowercase)."""
    rx = re.compile(pattern)
    i0 = start
    if after:
        rxa = re.compile(after)
        i0 = next((i for i, (l, _) in enumerate(tab) if i >= start and rxa.search(re.sub(r"\s+", "", l.lower()))), None)
        if i0 is None:
            return None, None
    for i, (l, v) in enumerate(tab[i0:], i0):
        if rx.search(re.sub(r"\s+", "", l.lower())):
            return i, v
    return None, None


def one(pattern):
    m = sorted(glob.glob(str(SRC / pattern)))
    return Path(m[-1]) if m else None


def merged(path):
    """Year tables from every sheet of a file (the BTr splits long series across sheets)."""
    return [table(rows) for _, rows in sheets(path)]


def series(tabs, pattern, after=None):
    out = {}
    for t in tabs:
        _, v = find(t, pattern, after)
        for k, x in (v or {}).items():
            if isinstance(k, int):
                out.setdefault(k, x)
    return out


def latest_month_file(prefix_rx):
    best = None
    for p in SRC.glob("*.xlsx"):
        m = re.search(prefix_rx + r"[_-]?([A-Za-z]+)[_-]?(20\d\d)", p.name)
        if m and m.group(1)[:3].lower() in MONTHS:
            key = (int(m.group(2)), MONTHS.index(m.group(1)[:3].lower()))
            if best is None or key > best[0]:
                best = (key, p)
    return best[1] if best else None


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def build(results):
    checks, errors, used = [], [], []
    f_sum, f_ds, f_debt = one("COR_Summary_Annual*"), one("COR*Debt-Service*Annual*"), one("DEBT-STOCK-ANNUAL*")
    f_gsa, f_gsm = one("GS-Rates_Annual*"), one("GS-Rates_Monthly*")
    for name, f in (("cash operations summary", f_sum), ("debt service", f_ds), ("debt stock", f_debt)):
        if not f:
            errors.append(f"missing the Treasury's {name} file in seed/fiscal/btr/ (run fetch_fiscal_seeds.sh)")
    if errors:
        return None, errors
    S = merged(f_sum)
    D = merged(f_ds)
    K = merged(f_debt)
    used += [(f_sum, "cor"), (f_ds, "cor"), (f_debt, "debt")]
    rev, exp_ = series(S, r"^revenues"), series(S, r"^expenditures")
    ip, defi = series(S, r"^interestpayment"), series(S, r"^surplus")
    gdp = series(S, r"^gdp$")
    fin_ext, fin_dom = series(S, r"^external\(net\)"), series(S, r"^domestic\(net\)")
    ip_ds = series(D, r"interestpayment")
    ip_dom = series(D, r"^domestic$", after=r"interestpayment")
    ip_ext = series(D, r"^external$", after=r"interestpayment")
    amort = series(D, r"amortiz")
    debt = series(K, r"^actual$")
    debt_dom = series(K, r"^actual$", after=r"^domesticdebt")
    debt_ext = series(K, r"^actual$", after=r"^externaldebt")
    years = [y for y in sorted(set(rev) & set(ip) & set(defi) & set(debt)) if y >= FIRST]
    if not years:
        return None, ["no year found in all of: revenues, interest payments, surplus/deficit, debt stock"]
    for y in years:
        if abs(rev[y] - exp_[y] - defi[y]) > 2:
            errors.append(f"{y}: revenues − expenditures = {rev[y]-exp_[y]:,.0f} but the surplus/deficit row says {defi[y]:,.0f}")
        if y in ip_ds and abs(ip_ds[y] - ip[y]) > max(2, 0.005 * ip[y]):
            errors.append(f"{y}: interest {ip[y]:,.0f} in the summary but {ip_ds[y]:,.0f} in the debt-service file")
        if y in ip_dom and y in ip_ext and abs(ip_dom[y] + ip_ext[y] - ip_ds.get(y, ip[y])) > 2:
            errors.append(f"{y}: domestic + external interest ≠ total")
    checks.append(f"revenues − expenditures = deficit, and interest agrees between the summary and the debt-service file, {years[0]}–{years[-1]}")

    rate = {}
    for y in years:
        if y - 1 in debt:
            r = ip[y] / ((debt[y - 1] + debt[y]) / 2) * 100
            if not 0.5 <= r <= 20:
                errors.append(f"{y}: average rate {r:.1f}% is outside 0.5–20%")
            rate[y] = round(r, 3)
    # auction rates
    gs = {}
    if f_gsa:
        used.append((f_gsa, "gs"))
        t = merged(f_gsa)[0]
        for key, rx in (("t91", r"^91-?day"), ("t182", r"^182-?day"), ("t364", r"^364-?day"), ("b10", r"^10-?year")):
            _, v = find(t, rx)
            gs[key] = {k: round(x, 3) for k, x in (v or {}).items() if isinstance(k, int)}
    monthly = {"months": [], "t91": [], "t364": [], "b10": []}
    if f_gsm:
        used.append((f_gsm, "gs"))
        for title, rows in sheets(f_gsm):
            if not re.fullmatch(r"20\d\d", title.strip()) or int(title) < 2015:
                continue
            t = table(rows, "month")
            vals = {}
            for key, rx in (("t91", r"^91-?day"), ("t364", r"^364-?day"), ("b10", r"^10-?year")):
                _, v = find(t, rx)
                vals[key] = v or {}
            for m in range(1, 13):
                if any(m in vals[k] for k in vals):
                    monthly["months"].append(f"{title}-{m:02d}")
                    for k in ("t91", "t364", "b10"):
                        monthly[k].append(vals[k].get(m))
        order = sorted(range(len(monthly["months"])), key=lambda i: monthly["months"][i])
        monthly = {k: [v[i] for i in order] for k, v in monthly.items()}

    # the current year to date and the latest month's debt
    ytd = None
    f_ytd = latest_month_file(r"COR_Summary")
    if f_ytd:
        used.append((f_ytd, "cor"))
        _, rows = next(sheets(f_ytd))
        t = table(rows, "month")
        h, cols = header(rows, "month")
        months_in = sorted(k for k in cols.values() if k != "total")
        yr = int(re.search(r"(20\d\d)", f_ytd.name).group(1))
        get = lambda rx: (find(t, rx)[1] or {}).get("total")
        ytd = {"year": yr, "through": MONTHS[months_in[-1] - 1].title(), "revenue": get(r"^revenues"), "expenditure": get(r"^expenditures"),
               "interest": get(r"^interestpayment"), "deficit": get(r"^surplus"),
               "financing_external": get(r"^external\(net\)"), "financing_domestic": get(r"^domestic\(net\)")}
        if None in (ytd["revenue"], ytd["interest"], ytd["deficit"]):
            errors.append(f"{f_ytd.name}: could not read revenues, interest and deficit from the Total column")
        elif abs(ytd["revenue"] - ytd["expenditure"] - ytd["deficit"]) > 2:
            errors.append(f"{f_ytd.name}: revenues − expenditures ≠ deficit")
    latest = None
    f_ld = latest_month_file(r"NG-Debt-web")
    if f_ld:
        used.append((f_ld, "debt"))
        _, rows = next(sheets(f_ld))
        t = table(rows, "month")
        h, cols = header(rows, "month")
        last = max(k for k in cols.values() if k != "total")
        g = lambda rx: (find(t, rx)[1] or {}).get(last)
        latest = {"year": int(re.search(r"(20\d\d)", f_ld.name).group(1)), "month": MONTHS[last - 1].title(),
                  "total": g(r"^total$"), "domestic": g(r"domesticdebt"), "external": g(r"externaldebt"), "fx": g(r"forex")}
        if latest["total"] and latest["domestic"] and latest["external"] and abs(latest["domestic"] + latest["external"] - latest["total"]) > 2:
            errors.append(f"{f_ld.name}: domestic + external ≠ total")

    # budgeted interest (GAA 'Debt Interest Payments') from the budget build, for comparison with interest paid
    budget = {}
    ag = json.loads((results / "agencies.json").read_text())
    for r in ag["rows"]:
        if r[1] == "A" and re.search(r"interest", r[5], re.I):
            for y, g_, n_ in zip(ag["years"], r[6], r[7]):
                b = budget.setdefault(y, {"gaa": None, "nep": None})
                if g_:
                    b["gaa"] = (b["gaa"] or 0) + g_ / 1000
                if n_:
                    b["nep"] = (b["nep"] or 0) + n_ / 1000
    if errors:
        return None, errors
    T = lambda d, y: None if d.get(y) is None else round(d[y], 1)
    out = {
        "built": datetime.date.today().isoformat(), "unit": "million pesos",
        "years": years,
        "rows": {
            "revenue": [T(rev, y) for y in years], "expenditure": [T(exp_, y) for y in years],
            "deficit": [T(defi, y) for y in years], "gdp": [T(gdp, y) for y in years],
            "interest": [T(ip, y) for y in years], "interest_domestic": [T(ip_dom, y) for y in years],
            "interest_external": [T(ip_ext, y) for y in years], "amortization": [T(amort, y) for y in years],
            "financing_domestic": [T(fin_dom, y) for y in years], "financing_external": [T(fin_ext, y) for y in years],
            "debt": [T(debt, y) for y in years], "debt_domestic": [T(debt_dom, y) for y in years], "debt_external": [T(debt_ext, y) for y in years],
            "avg_rate": [rate.get(y) for y in years],
            "t91": [gs.get("t91", {}).get(y) for y in years], "t364": [gs.get("t364", {}).get(y) for y in years],
            "b10": [gs.get("b10", {}).get(y) for y in years],
            "interest_budgeted": [None if budget.get(y, {}).get("gaa") is None else round(budget[y]["gaa"], 1) for y in years],
        },
        "budget_interest": {str(y): v for y, v in sorted(budget.items()) if v["gaa"] or v["nep"]},
        "ytd": ytd, "latest_debt": latest, "monthly_rates": monthly,
        "checks": checks,
        "sources": [{"file": Path(f).name, "page": PAGES[k], "sha256": sha(f)} for f, k in used],
    }
    return out, []


def main():
    results = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results"
    out, errors = build(results)
    if errors:
        print("fiscal: NOT published:\n  " + "\n  ".join(errors))
        (results / "fiscal.json").unlink(missing_ok=True)
        return 0  # the budget explorer is published without the debt section
    (results / "fiscal.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    sums = results / "SHA256SUMS"
    if sums.exists():
        keep = [l for l in sums.read_text().splitlines() if not l.endswith("  fiscal.json")]
        sums.write_text("\n".join(keep + [f"{sha(results / 'fiscal.json')}  fiscal.json"]) + "\n")
    y = out["years"]
    print(f"fiscal: {y[0]}–{y[-1]}; {out['ytd']['through'] if out['ytd'] else '-'} {out['ytd']['year'] if out['ytd'] else ''} to date; "
          f"debt as of {out['latest_debt']['month'] if out['latest_debt'] else '-'}; {len(out['monthly_rates']['months'])} months of auction rates")
    return 0


if __name__ == "__main__":
    sys.exit(main())
