#!/usr/bin/env python3
"""Read senators' budget amendments from official Senate documents into amendments/extracted/*.csv.

  python3 pipeline/extract_amendments.py            download the documents in amendments/sources.json and read them
  python3 pipeline/extract_amendments.py --offline  read only documents already in seed/amendments/ or data/raw/amendments/
  python3 pipeline/extract_amendments.py --text FILE --year 2026 --url URL   read one text file (for tests)

What it reads: the Senate Journal records each senator's floor amendments under a heading
"PROPOSED AMENDMENTS OF SENATOR <NAME>", and the Senate Budget Transparency Portal publishes the
amendments of senators carried in the law. Within each senator's block, every paragraph that names an
amount (P1,000,000 / PHP 1.5 billion / ₱50 million) becomes one row: the senator, the agency named
in the paragraph (matched to DBM's agency list), the amount in thousand pesos, the action recorded
(approved, withdrawn...) and the page. Rows are written with reviewed = no, and the site labels
them as read by machine. To confirm a row, copy it to amendments/curated.csv with reviewed = yes.
Nothing is guessed: a paragraph with no amount, or outside a named senator's block, is skipped.
"""
import argparse, csv, hashlib, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

HEAD = re.compile(r"^\s*PROPOSED\s+AMENDMENTS?\s+OF\s+(?:SENATOR|SEN\.)\s+([A-ZÑ][A-ZÑ.\-' ]{1,40}?)\s*(\(([A-Z])\))?\s*$", re.M)
AMT = re.compile(r"(?<![A-Za-z])(?:₱|PHP|Php|P)\s?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*(trillion|billion|million|thousand|B|M)?\b", re.I)
ACTION = [("withdrawn", re.compile(r"\bwithdr[ae]w", re.I)), ("not approved", re.compile(r"\b(rejected|lost|not approved|disapproved)\b", re.I)),
          ("approved", re.compile(r"\b(approved|accepted|adopted|carried)\b", re.I))]
COLS = ["fiscal_year", "chamber", "proponent", "agency", "item", "amount_thousand_php", "action",
        "source_title", "source_url", "source_page", "excerpt", "reviewed"]


def to_thousand(num, unit):
    v = float(num.replace(",", ""))
    u = (unit or "").lower()
    mult = {"trillion": 1e12, "billion": 1e9, "b": 1e9, "million": 1e6, "m": 1e6, "thousand": 1e3}.get(u, 1)
    return round(v * mult / 1000)


def agency_names():
    p = ROOT / "results" / "agencies.json"
    if not p.exists():
        return []
    rows = json.loads(p.read_text())["rows"]
    names = set()
    for r in rows:
        names.add(r[5])
        m = re.search(r"\(([A-Za-z&-]{2,10})\)\s*$", r[3] or "")
        names.add(r[3])
        if m:
            names.add(m.group(1))
    return sorted((n for n in names if n and len(n) >= 2), key=len, reverse=True)


def find_agency(text, names):
    for n in names:
        if len(n) <= 6:  # acronyms must stand alone
            if re.search(r"(?<![A-Za-z])" + re.escape(n) + r"(?![A-Za-z])", text):
                return n
        elif n.lower() in text.lower():
            return n
    return ""


def paragraphs(text):
    """Paragraphs with the page each starts on. Pages are separated by form feeds."""
    out = []
    for pno, page in enumerate(text.split("\f"), 1):
        for para in re.split(r"\n\s*\n", page):
            p = re.sub(r"\s+", " ", para).strip()
            if p:
                out.append((pno, p))
    return out


def extract(text, year, url, title, names):
    rows = []
    paras = paragraphs(text)
    who = None
    for i, (pno, p) in enumerate(paras):
        m = HEAD.match(p.upper()) if len(p) < 80 else None
        if m:
            name = m.group(1).strip().title()
            ini = m.group(3)
            who = f"Sen. {name}" + (f" ({ini}.)" if ini else "")
            continue
        if re.match(r"^\s*(PROPOSED\s+AMENDMENTS?\s+OF\s+THE\s+COMMITTEE|APPROVAL ON SECOND READING|SUSPENSION OF SESSION|ADJOURNMENT)", p.upper()):
            who = None
            continue
        if not who:
            continue
        amts = list(AMT.finditer(p))
        if not amts:
            continue
        follow = " ".join(q for _, q in paras[i + 1:i + 3])
        action = ""
        for name, rx in ACTION:
            if rx.search(p) or rx.search(follow[:300]):
                action = name
                break
        a = max(amts, key=lambda x: to_thousand(x.group(1), x.group(2)))
        rows.append({"fiscal_year": year, "chamber": "Senate", "proponent": who, "agency": find_agency(p, names),
                     "item": p[:200], "amount_thousand_php": to_thousand(a.group(1), a.group(2)), "action": action,
                     "source_title": title, "source_url": url, "source_page": pno, "excerpt": p[:600], "reviewed": "no"})
    return rows


def pdf_text(path):
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        return "\f".join((pg.extract_text() or "") for pg in pdf.pages)


def write(rows, name):
    out = ROOT / "amendments" / "extracted"
    out.mkdir(parents=True, exist_ok=True)
    p = out / name
    with open(p, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--text")
    ap.add_argument("--year", type=int)
    ap.add_argument("--url", default="")
    a = ap.parse_args()
    names = agency_names()
    if a.text:
        rows = extract(Path(a.text).read_text(), a.year, a.url, "test", names)
        for r in rows:
            print(json.dumps(r, ensure_ascii=False))
        return 0
    from build import download  # same downloader as the budget files (validates content type)
    src = json.loads((ROOT / "amendments" / "sources.json").read_text())
    total = 0
    for d in src["documents"]:
        h = hashlib.sha256(d["url"].encode()).hexdigest()[:10]
        seed = ROOT / "seed" / "amendments" / f"{h}.pdf"
        raw = ROOT / "data" / "raw" / "amendments" / f"{h}.pdf"
        path = seed if seed.exists() else raw
        if not path.exists() and not a.offline:
            ok = _download_pdf(d["url"], raw)
            if not ok:
                print(f"amendments: could not download {d['url']}")
                continue
        if not path.exists():
            continue
        try:
            text = pdf_text(path)
        except Exception as e:
            print(f"amendments: could not read {d['url']}: {e}")
            continue
        rows = extract(text, d["fiscal_year"], d["url"], d["title"], names)
        write(rows, f"senate_{d['fiscal_year']}_{h}.csv")
        print(f"amendments: {len(rows)} rows from {d['title']}")
        total += len(rows)
    print(f"amendments: {total} machine-read rows")
    return 0


def _download_pdf(url, dest):
    import requests
    try:
        r = requests.get(url, timeout=120, headers={"User-Agent": "Mozilla/5.0"})
    except Exception:
        return False
    if r.status_code != 200 or not r.content.startswith(b"%PDF"):
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(r.content)
    return True


if __name__ == "__main__":
    sys.exit(main())
