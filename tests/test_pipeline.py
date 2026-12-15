#!/usr/bin/env python3
"""Offline tests: file readers, aggregation and checks, NEP-vs-GAA alignment, amendments. No network."""
import csv, json, os, sys, tempfile, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import readers, build, amendments, extract_amendments  # noqa: E402

FAILS = []
def ok(cond, msg):
    if not cond:
        FAILS.append(msg)

HDR = ["DEPARTMENT", "UACS_DPT_DSC", "AGENCY", "UACS_AGY_DSC", "PREXC_FPAP_ID", "DSC", "OPERUNIT", "UACS_OPER_DSC",
       "UACS_REG_ID", "FUNDCD", "UACS_FUNDSUBCAT_DSC", "UACS_EXP_CD", "UACS_EXP_DSC", "UACS_SOBJ_CD", "UACS_SOBJ_DSC", "AMT"]
def rec(dept, dname, agy, aname, pap, dsc, exp, amt, reg="13"):
    return [dept, dname, agy, aname, pap, dsc, "0100000", "Central Office", reg, "01101101", "Specific Budgets", exp, "", "5010101001", "Salary", amt]

def rows_dpwh(projects):
    out = []
    for i, (pap, amt) in enumerate(projects):
        out.append(rec("18", "Department of Public Works and Highways (DPWH)", "001", "Office of the Secretary", pap, f"Project {i}", "6", amt))
    return out

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    # 1. xlsx in DBM layout: title row, header row, a grand-total row, line items, other agencies to pass the agency-count check
    import openpyxl
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["(In Thousand Pesos)"]); ws.append(HDR)
    body = [rec("07", "Department of Education (DepEd)", "001", "Office of the Secretary", "310400100002000", "Operation of Schools", "2", 1000),
            rec("07", "Department of Education (DepEd)", "001", "Office of the Secretary", "310400100002000", "Operation of Schools", "1", 500)]
    for k in range(25):
        body.append(rec(f"{k+20:02d}", f"Dept {k} (D{k})", "001", f"Agency {k}", "100000100001000", "General management and supervision", "1", 10))
    total = sum(r[-1] for r in body)
    ws.append(["", "", "", "", "", "", "", "", "", "", "", "", "", "", "", total])
    for r in body: ws.append(r)
    wb.save(td / "gaa.xlsx")
    d = build.read_year("gaa", 2030, [td / "gaa.xlsx"])
    ok(d["grand"] == total, f"grand-total row read ({d['grand']})")
    ok(abs(d["total"] - total) < 1e-6, "line items add up")
    k = [x for x in d["lines"] if x[1] == "310400100002000"][0]
    ok(d["lines"][k]["ps"] == 500 and d["lines"][k]["mooe"] == 1000, "expense classes split")
    build.OFFICIAL["gaa"]["2030"] = {"total": total}
    good, msg = build.check("gaa", 2030, d); ok(good, "check passes: " + msg)
    build.OFFICIAL["gaa"]["2030"] = {"total": total * 2}
    good, msg = build.check("gaa", 2030, d); ok(not good, "check rejects a total far from the headline")
    # 2. csv, unknown layout -> LayoutError naming the headers
    with open(td / "bad.csv", "w", newline="") as fh:
        csv.writer(fh).writerows([["Foo", "Bar"], ["1", "2"]])
    try:
        list(readers.iter_records(str(td / "bad.csv"))); ok(False, "bad layout should raise")
    except readers.LayoutError as e:
        ok("Foo" in str(e), "layout error lists the headers it saw")
    # 3. PDF and zip-of-PDF are refused cleanly
    (td / "a.pdf").write_bytes(b"%PDF-1.4 test")
    with zipfile.ZipFile(td / "z.zip", "w") as z: z.write(td / "a.pdf", "vol1.pdf")
    for f in ("a.pdf", "z.zip"):
        try:
            list(readers.iter_records(str(td / f))); ok(False, f"{f} should raise")
        except readers.LayoutError:
            pass
    # 4. JSON (BetterGov layout) with an NEP year level that must be filtered
    js = [dict(zip(HDR, r)) | {"LVL": "FY2031-FERB"} for r in body] + [dict(zip(HDR, body[0])) | {"LVL": "FY2030-ACTUAL", "AMT": "999999"}]
    for x in js: x["AMT"] = str(x["AMT"])
    (td / "n.json").write_text(json.dumps(js))
    d2 = build.read_year("nep", 2031, [td / "n.json"])
    ok(abs(d2["total"] - total) < 1e-6 and d2["lvl_skipped"] == 1, "NEP rows of other years are skipped")

    # 5. alignment: NEP lists DPWH as two lump sums, GAA itemises 40 projects under the same 7-digit programs
    nep = rows_dpwh([("320101104029000", 5000), ("300215105143000", 3000)])
    gaa = rows_dpwh([(f"3201011{n:08d}", 150) for n in range(20)] + [(f"3002151{n:08d}", 100) for n in range(20)] + [("3999999000001000", 777)])
    def agg(rows):
        p = td / f"x{len(rows)}.csv"
        with open(p, "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(HDR); w.writerows(rows)
        return build.read_year("gaa", 2030, [p])["lines"]
    A, B = agg(gaa), agg(nep)
    lv = build.align_levels(A, B)
    ok(list(lv.values())[0] == 7, f"DPWH compared at program level 7 (got {lv})")
    E = agg([rec("07", "Department of Education (DepEd)", "001", "Office of the Secretary", f"31040010000{n}000", f"L{n}", "2", 100) for n in range(5)])
    ok(list(build.align_levels(E, E).values())[0] == 15, "same lines compared line by line")

    # 6. amendments: rows without a source URL are dropped; agency matched by acronym
    ags = [{"key": "D07-001", "cls": "D", "dept": "07", "dept_name": "Department of Education (DepEd)", "agy": "001", "name": "Office of the Secretary", "gaa": [], "nep": []},
           {"key": "D13-001", "cls": "D", "dept": "13", "dept_name": "Department of Health (DOH)", "agy": "001", "name": "Office of the Secretary", "gaa": [], "nep": []}]
    (td / "am").mkdir()
    with open(td / "am" / "curated.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(amendments.COLS)
        w.writerow([2026, "Senate", "Sen. Test", "DOH", "Hospitals", "2500000", "approved", "Journal", "https://example.org/j.pdf", "3", "", "yes"])
        w.writerow([2026, "Senate", "Sen. NoSource", "DOH", "x", "1", "", "", "not-a-url", "", "", "yes"])
    r = amendments.load(td / "am", ags, {})
    ok(len(r["data"]["rows"]) == 1, "amendment without a source is dropped")
    ok(r["data"]["rows"][0][3] == 1 and r["data"]["rows"][0][12] is True, "agency matched by department acronym; reviewed flag kept")

# 6b. fund-based layout (FY2017 special purpose funds): authorisation -> department, fund -> agency; unprogrammed skipped
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    with open(td / "spf.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["UACS_AUTH_ID", "UACS_AUTH_DSC", "UACS_FUNDSUBCAT_ID", "UACS_FUNDSUBCAT_DSC", "UACS_FPAP_ID", "DSC", "UACS_EXP_CD", "UACS_SOBJ_CD", "AMT"])
        w.writerow(["04", "Automatic Appropriations", "110", "Debt Interest Payments", "101", "Interest", "3", "5030000000", 100])
        w.writerow(["01", "New General Appropriations", "406", "Miscellaneous Personnel Benefits Fund", "102", "PBB", "", "5010299014", 50])
        w.writerow(["05", "", "429", "", "103", "Standby", "", "5020000000", 999])
    d = build.read_year("gaa", 2017, [td / "spf.csv"])
    cls = sorted(v["cls"] for v in d["agencies"].values())
    ok(cls == ["A", "S"] and d["total"] == 150, f"fund layout mapped, unprogrammed skipped ({cls}, {d['total']})")
    k = [x for x in d["lines"] if d["agencies"][x[0]]["cls"] == "S"][0]
    ok(d["lines"][k]["ps"] == 50, "expense class from the object code when the class column is missing")

# 7. Senate Journal reader on the fictional fixture
txt = (ROOT / "tests" / "fixtures" / "journal_sample.txt").read_text()
rows = extract_amendments.extract(txt, 2026, "https://example.org/j.pdf", "fixture", ["Department of Health (DOH)", "National Irrigation Administration", "DOH"])
ok(len(rows) == 2, f"two senator amendments read, committee block skipped (got {len(rows)})")
ok(rows and rows[0]["amount_thousand_php"] == 2500000 and rows[0]["action"] == "approved", "amount and action read")
ok(len(rows) > 1 and rows[1]["proponent"] == "Sen. Sample (A.)" and rows[1]["action"] == "withdrawn", "initial and withdrawal read")
ok(not extract_amendments.AMT.search("step 5 of the plan"), "no false amount inside a word")

# 8. Treasury debt and interest reader, on the saved Treasury files (when present)
import fiscal  # noqa: E402
if any((ROOT / "seed" / "fiscal" / "btr").glob("COR_Summary_Annual*")) and (ROOT / "results" / "agencies.json").exists():
    out, errs = fiscal.build(ROOT / "results")
    ok(not errs, f"Treasury files pass their checks: {errs}")
    if out:
        r = out["rows"]
        ok(all(abs(a - b - c) <= 2 for a, b, c in zip(r["revenue"], r["expenditure"], r["deficit"])), "revenue - spending = deficit")
        ok(all(v is None or 0.5 <= v <= 20 for v in r["avg_rate"]), "average rates plausible")
        ok(out["latest_debt"] and out["latest_debt"]["total"] > r["debt"][-1] * 0.8, "latest month's debt read")

# 9. Senate General Summary of the budget bill (House version vs Senate version), on the saved PDF
import congress_versions  # noqa: E402
for pdf in sorted((ROOT / "seed" / "congress").glob("*/senate-general-summary.pdf")):
    tot, deps = congress_versions.parse(pdf)
    prog = tot.get("PROGRAMMED APPROPRIATIONS")
    ok(prog and len(deps) >= 40, f"{pdf.parent.name}: departments and funds read ({len(deps)})")
    if prog:
        ok(abs(sum(x["vals"][0] for x in deps) - prog[0]) <= 5, "House version adds up to the summary total")
        ok(abs(sum(x["vals"][4] for x in deps) - prog[4]) <= 5, "Senate version adds up to the summary total")
        ok(all(abs(sum(l["vals"][4] for l in x["letters"]) - x["vals"][4]) <= 2 for x in deps if x["letters"]), "agencies add up to departments")

if FAILS:
    print("PIPELINE TESTS FAILED:\n  " + "\n  ".join(FAILS)); sys.exit(1)
print("pipeline tests passed")
