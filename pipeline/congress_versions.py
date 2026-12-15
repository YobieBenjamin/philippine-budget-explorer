#!/usr/bin/env python3
"""The budget bill in Congress: House version vs Senate version, agency by agency, published only where three
official documents agree.

  python3 pipeline/congress_versions.py [results_dir]

Inputs, in seed/congress/<year>/ (official PDFs, unchanged):
  senate-general-summary.pdf             Senate Committee on Finance, General Summary of the bill as approved by
                                         the Senate on third reading (House amount, Senate change, Senate amount)
  house-bill-vol-*.pdf                   the House bill as passed on third reading (H.B. No. 10858 for FY2027)
  senate-annex-a.pdf                     the Senate's line-by-line amendments to the House bill
  committee-report-131-general-summary.pdf  the Senate Finance Committee's report before floor amendments

A row is published only if all three checks pass:
  1. the General Summary adds up: agencies to departments, departments to the Senate's totals, and
     House + change = Senate on the row;
  2. the House amount is printed in the House bill as a "TOTAL NEW APPROPRIATIONS" amount;
  3. if the Senate changed the row, the House amount, the change and the Senate amount are printed together on
     one line of the Senate's line-by-line amendments; if it did not (Senate amount = House amount), the House
     amount is also printed in the Finance Committee's report.
A total is published only if it is printed in at least three of these documents (the amount moved by the Senate
also equals the sum of the published rows' increases). Nothing is taken from any other source: no President's
proposal, no dates, no names. The Senate's documents do not name the senator behind each amendment.
"""
import json, re, sys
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


def pdf_text(path):
    """Text of a PDF with its layout, by pdftotext (poppler)."""
    import subprocess
    return subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, errors="ignore").stdout


def digits(line):
    return re.sub(r"[\s,]", "", line)


def main():
    results = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results"
    meta = json.loads((results / "meta.json").read_text())
    done = []
    for d in sorted((ROOT / "seed" / "congress").glob("*")):
        pdf = d / "senate-general-summary.pdf"
        if not pdf.exists():
            continue
        year = int(d.name)
        out_path = results / f"congress_{year}.json"
        out_path.unlink(missing_ok=True)
        house_pdfs = sorted(d.glob("house-bill-vol-*.pdf"))
        annex_pdf, cr_pdf = d / "senate-annex-a.pdf", d / "committee-report-131-general-summary.pdf"
        if not house_pdfs or not annex_pdf.exists() or not cr_pdf.exists():
            print(f"congress {year}: NOT published: the House bill, the Senate annex or the committee report is missing")
            continue
        totals, depts = parse(pdf)
        errs = []
        for dp in depts:  # check 1: the General Summary adds up
            if abs(dp["vals"][1] + dp["vals"][2] - dp["vals"][3]) > 1:
                errs.append(f"{dp['name']}: increase + decrease ≠ net")
            if abs(dp["vals"][0] + dp["vals"][3] - dp["vals"][4]) > 2:
                errs.append(f"{dp['name']}: House + net change ≠ Senate")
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
        prog = totals.get("PROGRAMMED APPROPRIATIONS")
        if not prog:
            errs.append("no programmed appropriations total found")
        else:
            for i in (0, 4):
                t = sum(dp["vals"][i] for dp in depts)
                if abs(t - prog[i]) > 5:
                    errs.append(f"departments and funds add to {t:,}, the summary says {prog[i]:,} (column {i})")
        if errs:
            print(f"congress {year}: NOT published (the General Summary does not add up):\n  " + "\n  ".join(errs[:20]))
            continue
        house_totals = set()
        for hp in house_pdfs:
            for line in pdf_text(hp).splitlines():
                if "TOTAL NEW APPROPRIATIONS" in line.upper():
                    house_totals.update(re.findall(r"\d{1,3}(?:,\d{3})+", line))
        annex_txt = pdf_text(annex_pdf)
        annex = [digits(l) for l in annex_txt.splitlines()]
        num = lambda t: set(re.findall(r"(?<![\d,])\d{1,3}(?:,\d{3})*(?![\d,])", t))
        cr_nums = num(pdf_text(cr_pdf))
        if len(house_totals) < 100 or len(annex) < 1000:
            print(f"congress {year}: NOT published: the House bill or the Senate annex could not be read")
            continue
        rows, excluded = [], []
        for dp in depts:
            items = dp["agencies"] if dp["agencies"] else [{"name": "", "group": "", "vals": dp["vals"]}]
            for a in items:
                h, inc, dec, net, sv = a["vals"]
                why = []
                if h and f"{h:,},000" not in house_totals:  # check 2
                    why.append("House amount not found in the House bill")
                if net:  # check 3
                    if not any((str(h) in l if h else True) and str(sv) in l and str(abs(net)) in l for l in annex):
                        why.append("Senate change not found in the Senate's line-by-line amendments")
                elif not h:
                    why.append("no amount in either version")
                elif f"{h:,}" not in cr_nums:
                    why.append("unchanged, but the House amount is not in the Finance Committee's report")
                row = [dp["num"], dp["name"], a["name"], a["group"], h, inc, dec, net, sv]
                (excluded if why else rows).append(row + ([why] if why else []))
        tot = {}
        def three(v):  # printed in the General Summary and in at least two other documents
            return sum([any(str(v) in l for l in annex), f"{v:,}" in cr_nums, f"{v:,},000" in house_totals]) >= 2
        if three(prog[0]):
            tot["house"] = prog[0]
        if three(prog[4]):
            tot["senate"] = prog[4]
        if any(str(prog[1]) in l for l in annex) and not excluded and sum(r[5] for r in rows) == prog[1]:
            tot["moved"] = prog[1]
        out = {"year": year, "unit": "thousand pesos",
               "scope": "programmed new appropriations: not the whole budget (automatic appropriations such as debt interest and the LGUs' share of national taxes, and standby unprogrammed appropriations, are not in it)",
               "bill": "H.B. No. 10858", "source_url": f"https://budget-transparency-portal.senate.gov.ph/public/Documents?gaa_year={year}",
               "documents": [p.name for p in [pdf] + house_pdfs + [annex_pdf, cr_pdf]],
               "totals": tot, "cols": ["dept_num", "department", "agency", "group", "house", "increase", "decrease", "net", "senate"],
               "rows": rows, "excluded": excluded}
        out_path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
        done.append(year)
        print(f"congress {year}: {len(rows)} rows pass all three checks, {len(excluded)} left out; totals published: {sorted(tot)}")
        for e in excluded[:20]:
            print("  left out:", e[1], "/", e[2], "-", "; ".join(e[-1]))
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
