"""Who proposed a change: amendments that an official record attributes to a named legislator.

Two inputs, both CSV with the same columns (amendments/README.md):
  amendments/curated.csv      rows a person has checked against the source document (reviewed = yes)
  amendments/extracted/*.csv  rows read by machine from Senate documents by extract_amendments.py (reviewed = no)

Nothing here infers a proponent. A row is shown only with the official document it came from, and
machine-read rows are labelled as such on the site. The House of Representatives does not publish
its members' individual amendments, so House rows exist only where an official record names one.
"""
import csv, re
from pathlib import Path

COLS = ["fiscal_year", "chamber", "proponent", "agency", "item", "amount_thousand_php", "action",
        "source_title", "source_url", "source_page", "excerpt", "reviewed"]


def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def match_agency(text, agencies):
    """Index of the agency named in text: exact name, then acronym in parentheses, then the longest name contained."""
    t = _norm(text)
    if not t:
        return None
    for i, a in enumerate(agencies):
        if _norm(a["name"]) == t:
            return i
    acr = {}
    for i, a in enumerate(agencies):
        m = re.search(r"\(([A-Za-z&-]{2,10})\)\s*$", a["dept_name"] or "")
        if m and a["cls"] == "D":
            acr.setdefault(m.group(1).lower(), []).append(i)
    if t in acr:  # department acronym: the department's main office (Office of the Secretary) if there is one
        cands = acr[t]
        for i in cands:
            if "secretary" in _norm(agencies[i]["name"]) or agencies[i]["agy"] == "001":
                return i
        return cands[0]
    best = None
    for i, a in enumerate(agencies):
        n = _norm(a["name"])
        if len(n) >= 8 and (n in t) and (best is None or len(n) > len(_norm(agencies[best]["name"]))):
            best = i
    return best


def _read(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        r = csv.DictReader(fh)
        for row in r:
            if not any((row.get(c) or "").strip() for c in COLS):
                continue
            yield row


def _amount(s):
    s = str(s or "").replace(",", "").strip()
    try:
        return round(float(s))
    except ValueError:
        return None


def load(folder, agencies, editions):
    folder = Path(folder)
    files = []
    if (folder / "curated.csv").exists():
        files.append((folder / "curated.csv", True))
    for p in sorted((folder / "extracted").glob("*.csv")) if (folder / "extracted").is_dir() else []:
        files.append((p, False))
    rows = []
    seen = set()
    for path, curated in files:
        for r in _read(path):
            url = (r.get("source_url") or "").strip()
            if not re.match(r"^https?://", url):
                continue  # every row must point at its source
            reviewed = curated and (r.get("reviewed") or "").strip().lower() in ("yes", "y", "true", "1")
            year = int(re.sub(r"\D", "", r.get("fiscal_year") or "0") or 0)
            key = (year, _norm(r.get("proponent")), _norm(r.get("item")), _amount(r.get("amount_thousand_php")), url)
            if key in seen:
                continue
            seen.add(key)
            rows.append([year, (r.get("chamber") or "").strip(), (r.get("proponent") or "").strip(),
                         match_agency(r.get("agency"), agencies), (r.get("agency") or "").strip(),
                         (r.get("item") or "").strip(), _amount(r.get("amount_thousand_php")),
                         (r.get("action") or "").strip(), (r.get("source_title") or "").strip(), url,
                         (r.get("source_page") or "").strip(), (r.get("excerpt") or "").strip()[:600], bool(reviewed)])
    rows.sort(key=lambda r: (-r[0], r[2], -(r[6] or 0)))
    by_year = {}
    for r in rows:
        y = by_year.setdefault(str(r[0]), {"rows": 0, "reviewed": 0, "proponents": set()})
        y["rows"] += 1
        y["reviewed"] += 1 if r[12] else 0
        y["proponents"].add(r[2])
    summary = {y: {"rows": v["rows"], "reviewed": v["reviewed"], "proponents": len(v["proponents"])} for y, v in by_year.items()}
    return {"summary": summary,
            "data": {"cols": ["year", "chamber", "proponent", "agency", "agency_text", "item", "amount", "action",
                              "source_title", "source_url", "source_page", "excerpt", "reviewed"], "rows": rows}}
