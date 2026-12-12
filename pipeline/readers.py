"""Read DBM budget files (GAA / NEP) in any of the layouts DBM has used, record by record.

Every reader yields plain dicts keyed by the canonical names below. DBM's UACS spreadsheets
(FY2016 on) use the column names in ALIASES; the first matching alias wins. A file whose header
row cannot be found raises LayoutError with the headers it saw, so the build report can show
exactly what changed instead of guessing.
"""
import csv, io, os, re, zipfile, tempfile

CANON = ["LVL", "DEPARTMENT", "UACS_DPT_DSC", "AGENCY", "UACS_AGY_DSC", "PREXC_FPAP_ID", "DSC",
         "OPERUNIT", "UACS_OPER_DSC", "UACS_REG_ID", "FUNDCD", "UACS_FUNDSUBCAT_DSC",
         "UACS_EXP_CD", "UACS_EXP_DSC", "UACS_OBJ_CD", "UACS_OBJ_DSC", "AMT"]

ALIASES = {
    "LVL": ["LVL", "LEVEL", "BUDGET_LEVEL", "YEAR"],
    "DEPARTMENT": ["DEPARTMENT", "DEPT", "DEPT_CD", "UACS_DPT_ID", "DEPARTMENT_CODE", "DPT_CD"],
    "UACS_DPT_DSC": ["UACS_DPT_DSC", "DEPT_DSC", "DEPARTMENT_DSC", "DEPARTMENT_NAME", "DPT_DSC"],
    "AGENCY": ["AGENCY", "AGY_CD", "AGENCY_CD", "UACS_AGY_ID", "AGENCY_CODE"],
    "UACS_AGY_DSC": ["UACS_AGY_DSC", "AGENCY_DSC", "AGY_DSC", "AGENCY_NAME"],
    "PREXC_FPAP_ID": ["PREXC_FPAP_ID", "UACS_FPAP_ID", "FPAP_ID", "PAP_CD", "PAP_CODE", "MFO_PAP_CD", "UACS_PAP_CD", "PAP"],
    "DSC": ["DSC", "PAP_DSC", "DESCRIPTION", "PARTICULARS", "PAP_DESCRIPTION"],
    "OPERUNIT": ["OPERUNIT", "OPER_UNIT", "OU_CD", "UACS_OPER_ID"],
    "UACS_OPER_DSC": ["UACS_OPER_DSC", "OPERUNIT_DSC", "OU_DSC", "OPER_DSC"],
    "UACS_REG_ID": ["UACS_REG_ID", "REGION", "REG_CD", "REGION_CD"],
    "FUNDCD": ["FUNDCD", "FUND_CD", "FUNDING_SOURCE", "UACS_FUND_CD"],
    "UACS_FUNDSUBCAT_DSC": ["UACS_FUNDSUBCAT_DSC", "FUND_DSC", "FUNDSUBCAT_DSC"],
    "UACS_EXP_CD": ["UACS_EXP_CD", "EXP_CD", "ALLOT_CLASS", "ALLOTMENT_CLASS"],
    "UACS_EXP_DSC": ["UACS_EXP_DSC", "EXP_DSC", "ALLOT_CLASS_DSC"],
    "UACS_OBJ_CD": ["UACS_SOBJ_CD", "UACS_OBJ_CD", "OBJ_CD", "SOBJ_CD", "OBJECT_CD"],
    "UACS_OBJ_DSC": ["UACS_SOBJ_DSC", "UACS_OBJ_DSC", "OBJ_DSC", "SOBJ_DSC"],
    "AMT": ["AMT", "AMOUNT", "AMT_THOUSAND", "TOTAL"],
    # fund-based layout (DBM's FY2017 special purpose funds file): no department/agency columns
    "AUTH_ID": ["UACS_AUTH_ID"],
    "AUTH_DSC": ["UACS_AUTH_DSC"],
    "FUNDSUBCAT_ID": ["UACS_FUNDSUBCAT_ID"],
}
REQUIRED = ["DEPARTMENT", "AGENCY", "DSC", "AMT"]


class LayoutError(Exception):
    pass


def _norm_header(h):
    return re.sub(r"[^A-Z0-9_]", "", str(h or "").strip().upper().replace(" ", "_"))


def map_header(row):
    """Return {canonical: column index} for a header row, or None if it is not a header row."""
    hs = [_norm_header(c) for c in row]
    out = {}
    for canon, names in ALIASES.items():
        for n in names:
            if n in hs:
                out[canon] = hs.index(n)
                break
    if all(k in out for k in REQUIRED):
        return out
    if all(k in out for k in ("FUNDSUBCAT_ID", "UACS_FUNDSUBCAT_DSC", "DSC", "AMT")) and ("AUTH_DSC" in out or "AUTH_ID" in out):
        out["_fund_layout"] = -1
        return out
    return None


AUTH = {"01": "New General Appropriations", "02": "Continuing Appropriations", "03": "Supplemental Appropriations",
        "04": "Automatic Appropriations", "05": "Unprogrammed Appropriations"}


def _fund_layout(rec):
    """Fund-based rows: the authorisation (new general / automatic) stands in for the department, the fund for the agency."""
    auth = rec.get("AUTH_DSC") or AUTH.get(str(rec.get("AUTH_ID") or "").zfill(2), "")
    rec["DEPARTMENT"] = str(rec.get("AUTH_ID") or "00").zfill(2)
    rec["UACS_DPT_DSC"] = auth
    rec["AGENCY"] = str(rec.get("FUNDSUBCAT_ID") or "")
    rec["UACS_AGY_DSC"] = rec.get("UACS_FUNDSUBCAT_DSC") or ""
    return rec


def _rows_to_records(rows, source):
    """rows: iterator of tuples. Finds the header in the first 30 rows."""
    seen = []
    cols = None
    for i, row in enumerate(rows):
        if cols is None:
            seen.append([str(c) for c in row if c not in (None, "")][:30])
            cols = map_header(row)
            if cols is None and i >= 30:
                raise LayoutError(f"{os.path.basename(source)}: no header row with {REQUIRED} in the first 30 rows; saw {seen[:6]}")
            continue
        rec = {}
        for k, j in cols.items():
            if k.startswith("_"):
                continue
            v = row[j] if j < len(row) else None
            if v is None:
                v = ""
            elif isinstance(v, float) and k != "AMT" and v.is_integer():
                v = str(int(v))
            rec[k] = str(v).strip() if k != "AMT" else v
        yield _fund_layout(rec) if "_fund_layout" in cols else rec
    if cols is None:
        raise LayoutError(f"{os.path.basename(source)}: empty or no header; saw {seen[:6]}")


def _json_records(path):
    import ijson
    with open(path, "rb") as fh:
        for r in ijson.items(fh, "item"):
            rec = {}
            for canon, names in ALIASES.items():
                for n in names:
                    if n in r:
                        rec[canon] = r[n]
                        break
            yield rec


def _xlsx_records(path):
    import openpyxl
    fh = open(path, "rb")  # a file object: DBM names some .xlsx files ".xls", and openpyxl refuses those by name
    wb = openpyxl.load_workbook(fh, read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            try:
                yield from _rows_to_records(ws.iter_rows(values_only=True), path)
            except LayoutError:
                if len(wb.worksheets) == 1:
                    raise
    finally:
        wb.close()
        fh.close()


def _xls_records(path):
    import xlrd
    book = xlrd.open_workbook(path, on_demand=True)
    found = False
    for sh in book.sheets():
        def rows():
            for i in range(sh.nrows):
                yield sh.row_values(i)
        try:
            yield from _rows_to_records(rows(), path)
            found = True
        except LayoutError:
            if book.nsheets == 1:
                raise
    if not found:
        raise LayoutError(f"{os.path.basename(path)}: no sheet with a recognisable header")


def _csv_records(path):
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as fh:
        yield from _rows_to_records(csv.reader(fh), path)


def sniff(path):
    with open(path, "rb") as fh:
        head = fh.read(8)
    if head.startswith(b"PK"):
        return "zip-or-xlsx"
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        return "xls"
    if head.lstrip()[:1] in (b"[", b"{"):
        return "json"
    if head[:4] == b"%PDF":
        return "pdf"
    return "text"


def iter_records(path):
    """Yield canonical records from a DBM file (xlsx, xls, csv, json, or a zip of those)."""
    kind = sniff(path)
    if kind == "zip-or-xlsx":
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if "[Content_Types].xml" in names:
                yield from _xlsx_records(path)
                return
            members = [n for n in names if re.search(r"\.(json|xlsx|xls|csv)$", n, re.I) and not n.startswith("__MACOSX")]
            if not members:
                raise LayoutError(f"{os.path.basename(path)}: zip holds no spreadsheet or JSON (only {len(names)} other files, e.g. {names[:3]})")
            with tempfile.TemporaryDirectory() as td:
                for m in sorted(members):
                    out = z.extract(m, td)
                    yield from iter_records(out)
        return
    if kind == "xls":
        yield from _xls_records(path)
    elif kind == "json":
        yield from _json_records(path)
    elif kind == "pdf":
        raise LayoutError(f"{os.path.basename(path)}: PDF only; no machine-readable line items")
    else:
        yield from _csv_records(path)


def amount(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace(",", "").strip()
    if s in ("", "-"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        x = float(s)
    except ValueError:
        return None
    return -x if neg else x
