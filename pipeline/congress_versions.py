#!/usr/bin/env python3
"""FY budget bill versions in Congress: read the Senate's General Summary (House bill vs Senate version).

  python3 pipeline/congress_versions.py [results_dir]

Input: seed/congress/<year>/senate-general-summary.pdf, the "General Summary" the Senate Committee on Finance
publishes with the bill as approved on third reading (Senate Budget Transparency Portal). Its table lists each
department, agency and special purpose fund (in thousand pesos): the General Appropriations Bill as passed by
the House, the Senate's increases and decreases, and the Senate version.

Output: results/congress_<year>.json with each line matched to the explorer's agencies, and the President's
proposal (NEP) for the same agency, for programmed new appropriations (the scope of the General Summary:
automatic appropriations are not in the bill's summary).

Checks (a failure leaves the file out): agencies add up to their department; departments and special purpose
funds add up to the summary's totals, for both versions; increase - decrease = net change on every line.
"""
import difflib, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NUM = r"(\(?[\d,]+\)?|-)"
ROW = re.compile(r"^(.*?)(?:^|\s+)" + r"\s+".join([NUM] * 5) + r"\s*$")
ROMAN = re.compile(r"^([IVXL]+)\.\s+(.*)$")
LETTER = re.compile(r"^([A-Z]{1,2})\.\s+(.*)$")


def n(s):
    s = s.replace(",", "")
    if s == "-":
        return 0
    return -int(s.strip("()")) if s.startswith("(") else int(s)


def norm(s):
    s = s.lower().replace("&", "and")
    s = re.sub(r"\(.*?\)", " ", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


HEADER = re.compile(r"^(COMMITTEE REPORT|\(FY 20\d\d GENERAL|By Department|\(In Thousand|FY 20\d\d General|\(INCLUDING|Department/Agency|Total Changes|Corporation/Fund|\(H\.B\. No|Prepared by)", re.I)
LABEL = re.compile(r"^([A-Z]{1,8})(?:\.(\d+)\s|\.\s)\s*(.*)$")
TOTAL_KEYS = ("PROGRAMMED APPROPRIATIONS", "UNPROGRAMMED APPROPRIATIONS", "TOTAL NEW APPROPRIATIONS",
              "TOTAL PROGRAMMED NEW APPROPRIATIONS", "SPECIAL PURPOSE FUNDS", "DEPARTMENTS", "TOTAL")


def roman(s):
    v = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
    if not s or any(c not in v for c in s):
        return None
    t = 0
    for a, b in zip(s, s[1:] + " "):
        t += -v[a] if b in v and v[b] > v[a] else v[a]
    return t


def parse(pdf):
    """Departments and special purpose funds (Roman numerals, in sequence), their lettered agencies, and
    numbered parts of an agency (G.1, G.2 ...). Returns (totals, departments); each department's
    "agencies" are its most detailed lines (an agency with numbered parts is replaced by its parts) and
    "letters" are its lettered lines, kept for the checks."""
    import pdfplumber
    with pdfplumber.open(pdf) as p:
        text = "\n".join(pg.extract_text() or "" for pg in p.pages)
    totals, depts, carry, section, dept, letter = {}, [], "", None, None, None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or HEADER.match(line):
            continue
        m = ROW.match(line)
        if not m:
            if section and (carry or LABEL.match(line)):
                carry = (carry + " " + line).strip()
            continue
        name = (carry + " " + m.group(1)).strip() if carry else m.group(1).strip()
        carry = ""
        vals = [n(x) for x in m.groups()[1:]]
        key = name.upper()
        if key in TOTAL_KEYS:
            totals.setdefault(key, vals)
            if key == "DEPARTMENTS":
                section = "D"
            continue
        if name.startswith("BUDGETS OF"):
            section = None
            continue
        if section is None:
            continue
        lab = LABEL.match(name)
        if not lab:
            continue
        code, part, title = lab.group(1), lab.group(2), lab.group(3).strip()
        if part is None and roman(code) == (len(depts) + 1):
            if "UNPROGRAMMED" in title.upper():
                section = None
                continue
            dept = {"num": code, "name": title, "vals": vals, "letters": []}
            depts.append(dept)
            letter = None
        elif dept is None:
            continue
        elif part is None:
            letter = {"code": code, "name": title, "vals": vals, "parts": []}
            dept["letters"].append(letter)
        elif letter is not None and code == letter["code"]:
            letter["parts"].append({"code": f"{code}.{part}", "name": title, "vals": vals})
    for dp in depts:
        dp["agencies"] = []
        for l in dp["letters"]:
            if l["parts"]:
                dp["agencies"] += [{"name": x["name"], "group": l["name"], "vals": x["vals"]} for x in l["parts"]]
            else:
                dp["agencies"].append({"name": l["name"], "group": "", "vals": l["vals"]})
    return totals, depts


def main():
    results = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results"
    meta = json.loads((results / "meta.json").read_text())
    ag = json.loads((results / "agencies.json").read_text())
    done = []
    for d in sorted((ROOT / "seed" / "congress").glob("*")):
        pdf = d / "senate-general-summary.pdf"
        if not pdf.exists():
            continue
        year = int(d.name)
        totals, depts = parse(pdf)
        errs = []
        for dp in depts:
            if any(abs(a - b - c) > 1 for a, b, c in [(dp["vals"][3], dp["vals"][1], dp["vals"][2])]):
                errs.append(f"{dp['name']}: increase + decrease ≠ net")
            for i in (0, 4):
                if dp["letters"]:
                    t = sum(l["vals"][i] for l in dp["letters"])
                    if abs(t - dp["vals"][i]) > 2:
                        errs.append(f"{dp['name']}: agencies add to {t:,} not {dp['vals'][i]:,}")
                for l in dp["letters"]:
                    if l["parts"]:
                        t = sum(x["vals"][i] for x in l["parts"])
                        if abs(t - l["vals"][i]) > 2:
                            errs.append(f"{dp['name']} / {l['name']}: parts add to {t:,} not {l['vals'][i]:,}")
            if abs(dp["vals"][0] + dp["vals"][3] - dp["vals"][4]) > 2:
                errs.append(f"{dp['name']}: House + net change ≠ Senate")
        prog = totals.get("PROGRAMMED APPROPRIATIONS") or totals.get("TOTAL PROGRAMMED NEW APPROPRIATIONS")
        if not prog:
            errs.append("no programmed appropriations total found")
        else:
            for i in (0, 4):
                s = sum(dp["vals"][i] for dp in depts)
                if abs(s - prog[i]) > 5:
                    errs.append(f"departments and funds add to {s:,}, the summary says {prog[i]:,} (column {i})")
        if errs:
            print(f"congress {year}: NOT published:\n  " + "\n  ".join(errs[:20]))
            (results / f"congress_{year}.json").unlink(missing_ok=True)
            continue
        # match to the explorer's agencies and add the NEP amount (programmed new appropriations only)
        yi = ag["years"].index(year) if year in ag["years"] else None
        A = ag["rows"]
        by_dept = {}
        for i, a in enumerate(A):
            if a[1] in ("D", "S"):
                by_dept.setdefault(norm(a[3]), []).append(i)
        out_rows, unmatched = [], []
        for dp in depts:
            dn = norm(dp["name"])
            cands = by_dept.get(dn) or next((v for k, v in by_dept.items() if dn and (dn in k or k in dn)), [])
            if not dp["agencies"]:  # a special purpose fund listed as one line
                fund = [i for i, a in enumerate(A) if a[1] == "S" and norm(a[5]) == dn] or cands
                nep = sum((A[i][7][yi] or 0) for i in fund) if (yi is not None and fund) else None
                out_rows.append([dp["num"], dp["name"], "", fund[0] if fund else None, nep] + dp["vals"] + [""])
                if not fund:
                    unmatched.append(dp["name"])
                continue
            for a in dp["agencies"]:
                an = norm(a["name"])
                hit = ([i for i in cands if norm(A[i][5]) == an]
                       or [i for i in cands if an and (an in norm(A[i][5]) or norm(A[i][5]) in an)]
                       or [i for i, x in enumerate(A) if x[1] in ("D", "S") and norm(x[5]) == an and (yi is None or x[7][yi])]
                       or sorted((i for i in cands if difflib.SequenceMatcher(None, an, norm(A[i][5])).ratio() > 0.85),
                                 key=lambda i: -difflib.SequenceMatcher(None, an, norm(A[i][5])).ratio()))
                i = hit[0] if hit else None
                nep = (A[i][7][yi] or 0) if (i is not None and yi is not None) else None
                if i is None:
                    unmatched.append(f"{dp['name']} / {a['name']}")
                out_rows.append([dp["num"], dp["name"], a["name"], i, nep] + a["vals"] + [a["group"]])
        out = {"year": year, "unit": "thousand pesos", "scope": "programmed new appropriations",
               "source": "Senate Committee on Finance, General Summary of H.B. No. %s as approved on third reading" % meta.get("hb", "10858"),
               "source_url": "https://budget-transparency-portal.senate.gov.ph/public/Documents?gaa_year=%d" % year,
               "totals": {"nep": sum((a[7][yi] or 0) for a in A if a[1] in ("D", "S")) if yi is not None else None,
                          "nep_all": next((e["total"] for e in meta["editions"] if e["id"] == f"NEP{year}"), None),
                          "house": prog[0], "senate": prog[4], "moved": prog[1],
                          "unprogrammed_house": (totals.get("UNPROGRAMMED APPROPRIATIONS") or [None] * 5)[0],
                          "unprogrammed_senate": (totals.get("UNPROGRAMMED APPROPRIATIONS") or [None] * 5)[4]},
               "cols": ["dept_num", "department", "agency", "agency_index", "nep", "house", "increase", "decrease", "net", "senate", "group"],
               "rows": out_rows, "unmatched": unmatched,
               "stages": json.loads((d / "stages.json").read_text()) if (d / "stages.json").exists() else []}
        (results / f"congress_{year}.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
        done.append(year)
        print(f"congress {year}: {len(out_rows)} lines; House {prog[0]:,}, Senate {prog[4]:,}; {len(unmatched)} not matched to an agency")
    meta["bills"] = done
    (results / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")))
    sums = results / "SHA256SUMS"
    if sums.exists():
        import hashlib
        names = ["meta.json"] + [f"congress_{y}.json" for y in done]
        keep = [l for l in sums.read_text().splitlines() if l.split("  ")[-1] not in names and not l.split("  ")[-1].startswith("congress_")]
        keep += [f"{hashlib.sha256((results / n).read_bytes()).hexdigest()}  {n}" for n in names]
        sums.write_text("\n".join(keep) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
