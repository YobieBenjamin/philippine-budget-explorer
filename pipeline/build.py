#!/usr/bin/env python3
"""Philippine Budget Explorer: build the index from the DBM budget files.

  python3 pipeline/build.py              download what is missing, build into output/, validate (exit 1 on failure)
  python3 pipeline/build.py --offline    use only seed/ and data/raw/ (no network)

For every year it tries, in order: seed/<kind>/<year>/ (saved by setup_on_mac.sh), the DBM download
(direct file or the spreadsheet links on DBM's page for that year), and the BetterGov.PH open copy of
the same DBM files. The first source whose line items pass the checks is used:
  * the line items add up exactly to the file's own grand-total row, when it has one;
  * they are within the tolerance of the headline total of the law (pipeline/official_totals.json);
  * at least 20 agencies.
A year that fails every source is left out and REPORT.md says why. The build fails only if no
General Appropriations Act year passes.

Amounts are kept in thousand pesos, as DBM publishes them.
"""
import argparse, collections, csv, datetime, gzip, hashlib, io, json, os, re, shutil, sys, time
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
from readers import iter_records, amount, LayoutError, sniff  # noqa: E402
import amendments as amend  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
SEED = ROOT / "seed"
OUT = Path(os.environ.get("PHB_OUTPUT_DIR", ROOT / "output"))
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
CFG = json.loads((ROOT / "pipeline" / "sources.json").read_text())
OFFICIAL = json.loads((ROOT / "pipeline" / "official_totals.json").read_text())
FIRST_YEAR = 2015
LOG = []


def log(msg):
    print(msg, flush=True)
    LOG.append(msg)


# ----------------------------------------------------------------------------- fetching

def _session():
    import requests
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept": "*/*"})
    return s


SESSION = None
DBM_DOWN = [False]   # set after repeated failures: DBM often refuses or stalls data-centre connections
DBM_FAILS = [0]


def http_get(url, timeout=120):
    global SESSION
    SESSION = SESSION or _session()
    dbm = "dbm.gov.ph" in url
    if dbm and DBM_DOWN[0]:
        return None
    for attempt in range(2 if dbm else 3):
        try:
            r = SESSION.get(url, timeout=(15, timeout), allow_redirects=True)
            if r.status_code == 200:
                if dbm:
                    DBM_FAILS[0] = 0
                return r
            if r.status_code in (403, 404, 410):
                break
        except Exception:  # network errors: retry, then give up
            pass
        time.sleep(2 * (attempt + 1))
    if dbm:
        DBM_FAILS[0] += 1
        if DBM_FAILS[0] >= 3 and not DBM_DOWN[0]:
            DBM_DOWN[0] = True
            log("DBM is not answering this machine; using seed copies and the BetterGov.PH copy for the rest of this build")
    return None


def download(url, dest):
    """Download url to dest; accept only real spreadsheets / zips / JSON (not an HTML error page)."""
    dest = Path(dest)
    if dest.exists() and dest.stat().st_size > 0:
        return True
    r = http_get(url, timeout=300)
    if r is None:
        return False
    body = r.content
    if body[:2] != b"PK" and body[:4] != b"\xd0\xcf\x11\xe0" and body.lstrip()[:1] not in (b"[", b"{"):
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(body)
    tmp.replace(dest)
    return True


def scan_page(url, pattern, year):
    """Spreadsheet links on a DBM page, filtered by pattern (or by the year when no pattern is set)."""
    r = http_get(url)
    if r is None:
        return []
    links = re.findall(r"""href=["']([^"']+?\.(?:xlsx|xls|csv))["']""", r.text, re.I)
    out = []
    for h in links:
        full = urljoin(url, h.replace(" ", "%20"))
        if pattern and pattern not in full:
            continue
        if not pattern and str(year) not in full:
            continue
        if full not in out:
            out.append(full)
    return out


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def attempts_for(kind, year, cfg, offline):
    """Sources to try for one year, in order, yielded lazily: a later source is fetched only if the earlier ones failed."""
    sd = SEED / kind / str(year)
    if sd.is_dir():
        files = sorted(p for p in sd.iterdir() if p.is_file() and not p.name.startswith("."))
        if files:
            yield ("seed copy of the DBM file" + ("s" if len(files) > 1 else ""), files, [str(p.relative_to(ROOT)) for p in files])
    rd = RAW / kind / str(year) / "dbm"
    if offline:
        if rd.is_dir() and any(rd.iterdir()):
            files = sorted(rd.iterdir())
            yield ("DBM (cached)", files, [f.name for f in files])
    elif not DBM_DOWN[0]:
        urls = list(cfg.get("files", []))
        for page in cfg.get("pages", []):
            for u in scan_page(page, cfg.get("link_pattern"), year):
                if u not in urls:
                    urls.append(u)
        got = []
        for u in urls:
            if DBM_DOWN[0]:
                break
            name = re.sub(r"[^A-Za-z0-9._-]+", "_", u.split("/wp-content/uploads/")[-1])[-120:]
            p = rd / name
            if download(u, p):
                got.append((p, u))
        if got:
            yield ("DBM", [p for p, _ in got], [u for _, u in got])
    bg = cfg.get("bettergov")
    if bg:
        local = os.environ.get("PHB_BETTERGOV_DIR")
        p = RAW / kind / str(year) / "bettergov" / bg
        url = CFG["bettergov_base"] + bg
        if local and (Path(local) / bg).exists():
            p = Path(local) / bg
        elif not offline:
            download(url, p)
        if p.exists():
            yield ("BetterGov.PH open copy of the DBM file", [p], [url])


# ----------------------------------------------------------------------------- reading

EXP = {"1": "ps", "2": "mooe", "3": "finex", "6": "co"}


def exp_class(code, dsc, obj=""):
    c = str(code or "").strip()
    if c in EXP:
        return EXP[c]
    o = re.sub(r"\D", "", str(obj or ""))  # UACS object code: 501 PS, 502 MOOE, 503 FinEx, 506/507 CO
    if o[:3] in ("501", "502", "503", "506", "507"):
        return {"501": "ps", "502": "mooe", "503": "finex", "506": "co", "507": "co"}[o[:3]]
    d = str(dsc or "").lower()
    if "personnel" in d:
        return "ps"
    if "maintenance" in d:
        return "mooe"
    if "financial" in d:
        return "finex"
    if "capital" in d:
        return "co"
    return "mooe"


def dept_class(name):
    n = (name or "").lower()
    if "automatic appropriation" in n:
        return "A"
    if "new general appropriation" in n or "special purpose" in n:
        return "S"
    return "D"


def norm_name(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s


def name_key(s):
    return re.sub(r"[^a-z0-9]+", " ", norm_name(s).lower()).strip()[:90]


def pap_key(pap, dsc):
    p = re.sub(r"\D", "", str(pap or ""))
    if p and set(p) != {"0"}:
        return p
    return "n:" + name_key(dsc)


def read_year(kind, year, paths):
    """Aggregate one year's files into agency and line totals. Returns a dict or raises LayoutError."""
    agencies = {}
    lines = {}
    grand = 0.0
    nrec = 0
    lvl_skipped = 0
    for path in paths:
        for r in iter_records(str(path)):
            a = amount(r.get("AMT"))
            if a is None or a == 0:
                continue
            lvl = str(r.get("LVL") or "")
            m = re.search(r"(20\d\d)", lvl)
            if m and int(m.group(1)) != year:
                lvl_skipped += 1
                continue
            dept = str(r.get("DEPARTMENT") or "").strip()
            agy = str(r.get("AGENCY") or "").strip()
            if not dept and not agy:
                grand = max(grand, a)
                continue
            dname = norm_name(r.get("UACS_DPT_DSC"))
            if "unprogrammed" in dname.lower():
                continue  # standby appropriations, excluded in every year (as in the law's headline total)
            cls = dept_class(dname)
            ak = f"{cls}{dept.zfill(2)}-{agy.zfill(3)}"
            if ak not in agencies:
                agencies[ak] = {"cls": cls, "dept": dept.zfill(2), "dept_name": dname,
                                "agy": agy.zfill(3), "agy_name": norm_name(r.get("UACS_AGY_DSC")) or dname}
            dsc = norm_name(r.get("DSC"))
            lk = (ak, pap_key(r.get("PREXC_FPAP_ID"), dsc))
            L = lines.get(lk)
            if L is None:
                L = lines[lk] = {"name": dsc, "pap": re.sub(r"\D", "", str(r.get("PREXC_FPAP_ID") or "")),
                                 "ps": 0.0, "mooe": 0.0, "finex": 0.0, "co": 0.0,
                                 "reg": collections.Counter(), "ou": collections.Counter()}
            L[exp_class(r.get("UACS_EXP_CD"), r.get("UACS_EXP_DSC"), r.get("UACS_OBJ_CD"))] += a
            reg = str(r.get("UACS_REG_ID") or "").strip()
            if reg:
                L["reg"][reg] += a
            ou = norm_name(r.get("UACS_OPER_DSC"))
            if ou:
                L["ou"][ou] += a
            nrec += 1
    total = sum(L["ps"] + L["mooe"] + L["finex"] + L["co"] for L in lines.values())
    return {"agencies": agencies, "lines": lines, "grand": grand, "total": total, "records": nrec, "lvl_skipped": lvl_skipped}


def check(kind, year, d):
    """Return (ok, message)."""
    msgs = []
    ok = True
    if d["records"] == 0:
        return False, "no line items with amounts"
    if d["grand"]:
        if abs(d["total"] - d["grand"]) > max(5.0, 1e-7 * d["grand"]):
            ok = False
            msgs.append(f"line items add up to {d['total']:,.0f} but the file's grand-total row says {d['grand']:,.0f}")
        else:
            msgs.append(f"matches the file's grand-total row ({d['grand']:,.0f})")
    off = OFFICIAL.get(kind, {}).get(str(year), {}).get("total")
    has_auto = any(v["cls"] == "A" for v in d["agencies"].values())
    if off and kind == "gaa" and not has_auto and 0.55 <= d["total"] / off <= 0.85:
        # DBM's FY2016-2017 spreadsheets cover departments and special purpose funds only; the rest of the law is
        # automatic appropriations (debt interest, internal revenue allotment), which these files do not list.
        d["scope"] = "new"
        msgs.append(f"new appropriations only: the file lists no automatic appropriations; its {d['total']:,.0f} is "
                    f"{d['total']/off:.0%} of the law's {off:,.0f}")
    elif off:
        dev = (d["total"] - off) / off
        tol = OFFICIAL.get(kind, {}).get(str(year), {}).get("tolerance", OFFICIAL["tolerance"])
        note = OFFICIAL.get(kind, {}).get(str(year), {}).get("note")
        if note:
            d["note"] = note
        if abs(dev) > tol:
            ok = False
            msgs.append(f"total {d['total']:,.0f} is {dev:+.1%} from the headline {off:,.0f}")
        else:
            msgs.append(f"within {abs(dev):.2%} of the headline total {off:,.0f}" + (f" ({note})" if note else ""))
    if len(d["agencies"]) < 20:
        ok = False
        msgs.append(f"only {len(d['agencies'])} agencies")
    return ok, "; ".join(msgs)


# ----------------------------------------------------------------------------- outputs

def r0(x):
    return int(round(x))


def top(counter, n=1, share=0.9):
    """The main value if it holds at least `share` of the amount, '*' when spread over several."""
    tot = sum(counter.values())
    if not tot:
        return []
    k, v = counter.most_common(1)[0]
    return [k] if v >= share * tot else ["*"]


def merge_renames(gaa_lines, nep_lines, ak_filter=None):
    """Map NEP line keys to GAA line keys: same key, else same agency and same normalised name."""
    m = {}
    by_name = collections.defaultdict(list)
    for (ak, lk), L in gaa_lines.items():
        by_name[(ak, name_key(L["name"]))].append((ak, lk))
    for k, L in nep_lines.items():
        if k in gaa_lines:
            m[k] = k
        else:
            c = by_name.get((k[0], name_key(L["name"])))
            if c and len(c) == 1 and c[0] not in nep_lines:
                m[k] = c[0]
    return m


def group_key(lk, level):
    if level == 0:
        return ""
    return lk[:level] if not lk.startswith("n:") else lk


def align_levels(a_lines, b_lines):
    """Per agency, the most detailed PAP level at which both documents list the same items.

    The NEP spreadsheet lists some agencies (notably DPWH) as lump-sum programs that the GAA then
    itemises into thousands of projects; comparing those line by line would call every project
    'added by Congress'. Level 15 = line by line; 11/9/7/5/3 = PAP-code prefix groups; 0 = agency total.
    """
    out = {}
    by_a, by_b = collections.defaultdict(dict), collections.defaultdict(dict)
    for k, L in a_lines.items():
        by_a[k[0]][k[1]] = line_total(L)
    for k, L in b_lines.items():
        by_b[k[0]][k[1]] = line_total(L)
    for ak in set(by_a) | set(by_b):
        A, B = by_a.get(ak, {}), by_b.get(ak, {})
        ta, tb = sum(A.values()) or 1, sum(B.values()) or 1
        if not A or not B:
            out[ak] = 15
            continue
        ca = sum(v for k, v in A.items() if k in B) / ta
        cb = sum(v for k, v in B.items() if k in A) / tb
        if min(ca, cb) >= 0.8 and len(A) <= 2 * len(B) + 5:
            out[ak] = 15
            continue
        out[ak] = 0
        for lv in (11, 9, 7, 5, 3):
            pa, pb = collections.Counter(), collections.Counter()
            for k, v in A.items():
                pa[group_key(k, lv)] += v
            for k, v in B.items():
                pb[group_key(k, lv)] += v
            ca = sum(v for k, v in pa.items() if k in pb) / ta
            cb = sum(v for k, v in pb.items() if k in pa) / tb
            if min(ca, cb) >= 0.85 and len(pa) <= 2 * len(pb) + 5:
                out[ak] = lv
                break
    return out


def line_total(L):
    return L["ps"] + L["mooe"] + L["finex"] + L["co"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--years", default="", help="limit to these years, e.g. 2024-2027 (for testing)")
    a = ap.parse_args()
    t0 = time.time()
    now_year = datetime.date.today().year
    yrs = None
    if a.years:
        lo, _, hi = a.years.partition("-")
        yrs = set(range(int(lo), int(hi or lo) + 1))

    built = {}      # (kind, year) -> data
    report = []     # rows for REPORT.md
    for kind in ("gaa", "nep"):
        conf = dict(CFG[kind])
        if kind == "gaa":  # pick up a newly published GAA without a code change
            for y in range(2026, now_year + 2):
                conf.setdefault(str(y), {"pages": [CFG["gaa_next"]["pages_pattern"].format(y=y)]})
        for ys, cfg in sorted(conf.items()):
            if ys.startswith("_"):
                continue
            year = int(ys)
            if yrs and year not in yrs:
                continue
            tried = []
            chosen = None
            for label, paths, prov in attempts_for(kind, year, cfg, a.offline):
                try:
                    d = read_year(kind, year, paths)
                except LayoutError as e:
                    tried.append(f"{label}: {e}")
                    continue
                except Exception as e:  # a corrupt download must not stop the other years
                    tried.append(f"{label}: could not read ({type(e).__name__}: {e})")
                    continue
                ok, msg = check(kind, year, d)
                if ok:
                    d.update(source=label, provenance=prov, checks=msg,
                             sha256={str(Path(p).name): sha256(p) for p in paths})
                    chosen = d
                    break
                tried.append(f"{label}: rejected, {msg}")
            if chosen:
                built[(kind, year)] = chosen
                log(f"{kind.upper()} {year}: {chosen['records']:,} records, {len(chosen['lines']):,} lines, "
                    f"{chosen['total']:,.0f} thousand pesos [{chosen['source']}; {chosen['checks']}]")
                report.append((kind, year, "published", chosen["source"], chosen["checks"], tried))
            else:
                why = cfg.get("note") or ("no source could be downloaded" if not tried else "every source failed the checks")
                log(f"{kind.upper()} {year}: not published ({why})" + "".join(f"\n    - {t}" for t in tried))
                report.append((kind, year, "not published", "", why, tried))

    gaa_years = sorted(y for k, y in built if k == "gaa")
    nep_years = sorted(y for k, y in built if k == "nep")
    if not gaa_years:
        log("FAIL: no General Appropriations Act year passed the checks")
        write_report(report, [], [], {}, failed=True)
        return 1

    # ---------------- agencies: one key per UACS department+agency code, latest name wins
    ag = {}
    for (kind, year) in sorted(built, key=lambda k: (k[1], k[0] == "gaa")):
        for k, v in built[(kind, year)]["agencies"].items():
            ag[k] = v
    ag_keys = sorted(ag, key=lambda k: (k[0] != "D", k))
    ag_idx = {k: i for i, k in enumerate(ag_keys)}
    years = list(range(min(FIRST_YEAR, gaa_years[0]), max(gaa_years + nep_years) + 1))
    yi = {y: i for i, y in enumerate(years)}

    def series(kind):
        s = {k: [None] * len(years) for k in ag_keys}
        for (kd, y), d in built.items():
            if kd != kind:
                continue
            for k in ag_keys:
                s[k][yi[y]] = 0
            for (ak, _), L in d["lines"].items():
                s[ak][yi[y]] += line_total(L)
        return {k: [None if v is None else r0(v) for v in vals] for k, vals in s.items()}

    gser, nser = series("gaa"), series("nep")
    agencies_out = []
    for k in ag_keys:
        v = ag[k]
        agencies_out.append({"key": k, "cls": v["cls"], "dept": v["dept"], "dept_name": v["dept_name"],
                             "agy": v["agy"], "name": v["agy_name"], "gaa": gser[k], "nep": nser[k]})

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "lines").mkdir(exist_ok=True)
    for f in (OUT / "lines").glob("*.json"):
        f.unlink()

    # ---------------- editions: each GAA year (compared with that year's NEP) and each NEP year (with the year before's GAA)
    editions = []
    congress = {}
    csv_rows = []

    def edition(eid, d, other, kind_other, emit_removed):
        lvl = align_levels(d["lines"], other["lines"]) if other else {}
        mp = merge_renames(d["lines"], other["lines"]) if other else {}
        other_by_line = {}
        for ok_, pk in mp.items():
            other_by_line[pk] = other_by_line.get(pk, 0) + line_total(other["lines"][ok_])
        groups, gidx = [], {}
        if other:
            gp, go = collections.Counter(), collections.Counter()
            gname, gcount = {}, collections.Counter()
            for side, src in (("p", d["lines"]), ("o", other["lines"])):
                for (ak, lk), L in src.items():
                    lv = lvl.get(ak, 15)
                    if lv == 15:
                        continue
                    gk = (ak, group_key(lk, lv))
                    (gp if side == "p" else go)[gk] += line_total(L)
                    if side == "p":
                        gcount[gk] += 1
                    nm = gname.get((gk, side))
                    if nm is None or line_total(L) > nm[1]:
                        gname[(gk, side)] = (L["name"], line_total(L))
            for gk in sorted(set(gp) | set(go), key=lambda k: -(gp[k] + go[k])):
                label = (gname.get((gk, "o")) or gname.get((gk, "p")))[0]
                gidx[gk] = len(groups)
                groups.append([ag_idx[gk[0]], gk[1] if not gk[1].startswith("n:") else "", label, r0(gp[gk]), r0(go[gk]), gcount[gk], lvl[gk[0]]])
        rows = []
        st, cnt = collections.Counter(), collections.Counter()
        per_ag = collections.defaultdict(lambda: [0.0, 0.0])
        for (ak, lk), L in d["lines"].items():
            tot = line_total(L)
            p, cls, g = None, "", None
            if other:
                per_ag[ak][0] += tot
                if lvl.get(ak, 15) == 15:
                    p = other_by_line.get((ak, lk), 0)
                    per_ag[ak][1] += p
                    if not p:
                        cls = "added"; st["added"] += tot; cnt["added"] += 1
                    elif r0(tot) > r0(p):
                        cls = "up"; st["up"] += tot - p; cnt["up"] += 1
                    elif r0(tot) < r0(p):
                        cls = "down"; st["down"] += p - tot; cnt["down"] += 1
                else:
                    g = gidx[(ak, group_key(lk, lvl[ak]))]
                    if groups[g][4] == 0:
                        cls = "added"
            rows.append([ag_idx[ak], L["pap"], L["name"], r0(tot), r0(L["ps"]), r0(L["mooe"]), r0(L["finex"]), r0(L["co"]),
                         (top(L["reg"]) or [""])[0], (top(L["ou"]) or [""])[0], None if p is None else r0(p), cls, g])
        if other:
            for G in groups:  # group-level agencies: count each group once
                ak = ag_keys[G[0]]
                per_ag[ak][1] += G[4]
                if G[4] == 0:
                    st["added"] += G[3]; cnt["added"] += G[5]
                elif G[3] == 0:
                    pass
                elif G[3] > G[4]:
                    st["up"] += G[3] - G[4]; cnt["up"] += 1
                elif G[3] < G[4]:
                    st["down"] += G[4] - G[3]; cnt["down"] += 1
            if emit_removed:  # proposed, but left out of the enacted law entirely
                for ok_, L in other["lines"].items():
                    ak = ok_[0]
                    lv = lvl.get(ak, 15)
                    if lv == 15:
                        if ok_ in mp:
                            continue
                        g = None
                    else:
                        g = gidx[(ak, group_key(ok_[1], lv))]
                        if groups[g][3] > 0:
                            continue
                    tot = line_total(L)
                    st["removed"] += tot; cnt["removed"] += 1
                    if lv == 15:
                        per_ag[ak][1] += tot
                    rows.append([ag_idx[ak], L["pap"], L["name"], 0, 0, 0, 0, 0,
                                 (top(L["reg"]) or [""])[0], (top(L["ou"]) or [""])[0], r0(tot), "removed", g])
        rows.sort(key=lambda r: -max(r[3], r[10] or 0))
        write_json(OUT / "lines" / f"{eid}.json", {"edition": eid, "cols": LINE_COLS, "rows": rows,
                                                    "group_cols": GROUP_COLS, "groups": groups})
        for r in rows:
            csv_rows.append([eid] + r[:12])
        return st, cnt, per_ag

    for y in gaa_years:
        d = built[("gaa", y)]
        nep = built.get(("nep", y))
        st, cnt, per_ag = edition(f"GAA{y}", d, nep, "nep", True)
        if nep:
            congress[str(y)] = {
                "nep_total": r0(nep["total"]), "gaa_total": r0(d["total"]),
                "added": r0(st["added"]), "added_n": cnt["added"], "up": r0(st["up"]), "up_n": cnt["up"],
                "down": r0(st["down"]), "down_n": cnt["down"], "removed": r0(st["removed"]), "removed_n": cnt["removed"],
                "agencies": sorted(([ag_idx[k], r0(v[0]), r0(v[1])] for k, v in per_ag.items()), key=lambda x: -abs(x[1] - x[2]))}
        editions.append({"id": f"GAA{y}", "kind": "gaa", "year": y, "total": r0(d["total"]), "lines": len(d["lines"]),
                         "compare": f"NEP{y}" if nep else None, "source": d["source"], "provenance": d["provenance"],
                         "checks": d["checks"], "law": CFG["gaa"].get(str(y), {}).get("law", ""),
                         "scope": d.get("scope", "all"), "note": d.get("note", ""), "law_total": OFFICIAL["gaa"].get(str(y), {}).get("total")})
    for y in nep_years:
        d = built[("nep", y)]
        prev = built.get(("gaa", y - 1))
        edition(f"NEP{y}", d, prev, "gaa", False)
        editions.append({"id": f"NEP{y}", "kind": "nep", "year": y, "total": r0(d["total"]), "lines": len(d["lines"]),
                         "compare": f"GAA{y-1}" if prev else None, "source": d["source"], "provenance": d["provenance"],
                         "checks": d["checks"], "enacted": ("gaa", y) in built})

    # ---------------- program history: lines found in two or more GAA years (same agency and code, or same name)
    hist = {}
    for y in gaa_years:
        for (ak, lk), L in built[("gaa", y)]["lines"].items():
            hk = (ak, lk)
            h = hist.setdefault(hk, {"name": L["name"], "s": [None] * len(years)})
            h["s"][yi[y]] = r0(line_total(L))
            h["name"] = L["name"]
    hist_rows = [[ag_idx[k[0]], k[1] if not k[1].startswith("n:") else "", v["name"], v["s"]]
                 for k, v in hist.items() if sum(1 for x in v["s"] if x) >= 2]
    hist_rows.sort(key=lambda r: -max(x or 0 for x in r[3]))

    # ---------------- amendments (Senate records name the senator; see amendments/README.md)
    am = amend.load(ROOT / "amendments", agencies_out, {e["id"]: e for e in editions})

    latest_gaa = gaa_years[-1]
    latest_nep = nep_years[-1] if nep_years else None
    meta = {
        "built": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"),
        "years": years, "gaa_years": gaa_years, "nep_years": nep_years,
        "latest_gaa": latest_gaa, "latest_nep": latest_nep,
        "default_edition": f"GAA{latest_gaa}",
        "unit": "thousand pesos",
        "editions": editions,
        "not_published": [{"kind": k, "year": y, "why": w} for k, y, st, _, w, _ in report if st != "published"],
        "congress": congress,
        "amendments": am["summary"],
    }
    write_json(OUT / "meta.json", meta)
    write_json(OUT / "agencies.json", {"cols": ["key", "cls", "dept", "dept_name", "agy", "name", "gaa", "nep"],
                                        "years": years, "rows": [[x[c] for c in ("key", "cls", "dept", "dept_name", "agy", "name", "gaa", "nep")] for x in agencies_out]})
    write_json(OUT / "history.json", {"years": years, "cols": ["agency", "pap", "name", "gaa"], "rows": hist_rows})
    write_json(OUT / "amendments.json", am["data"])
    with gzip.open(OUT / "lines.csv.gz", "wt", newline="", encoding="utf-8", compresslevel=9, ) as fh:
        w = csv.writer(fh)
        w.writerow(["edition", "department_code", "department", "agency_code", "agency", "pap_code", "description",
                    "total_thousand_php", "ps", "mooe", "finex", "co", "region_code", "operating_unit", "compare_thousand_php", "change"])
        for r in sorted(csv_rows, key=lambda r: (r[0], r[1], r[2], r[3])):
            A = agencies_out[r[1]]
            w.writerow([r[0], A["dept"], A["dept_name"], A["agy"], A["name"], r[2], safe_cell(r[3])] + r[4:])
    write_report(report, gaa_years, nep_years, congress)
    sums = []
    for p in sorted(OUT.rglob("*")):
        if p.is_file() and p.name != "SHA256SUMS":
            sums.append(f"{sha256(p)}  {p.relative_to(OUT)}")
    (OUT / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    log(f"Done in {time.time() - t0:.0f}s: {len(gaa_years)} GAA years {gaa_years}, {len(nep_years)} NEP years {nep_years}")
    return 0


LINE_COLS = ["agency", "pap", "name", "total", "ps", "mooe", "finex", "co", "region", "unit", "compare", "change", "group"]
GROUP_COLS = ["agency", "pap_prefix", "name", "total", "compare", "lines", "level"]


def safe_cell(s):
    """Neutralise spreadsheet formulas in exported text cells."""
    s = str(s)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))


def write_report(report, gaa_years, nep_years, congress, failed=False):
    L = ["# Build report", "", f"Built {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M} UTC.", ""]
    if failed:
        L += ["**FAILED: no General Appropriations Act year passed the checks. Nothing was published.**", ""]
    L += ["| Kind | Year | Status | Source | Checks |", "|---|---|---|---|---|"]
    for kind, y, st, src, msg, tried in sorted(report, key=lambda r: (r[0], r[1])):
        L.append(f"| {kind.upper()} | {y} | {st} | {src} | {msg} |")
    L += ["", "## Sources tried", ""]
    for kind, y, st, src, msg, tried in sorted(report, key=lambda r: (r[0], r[1])):
        if tried:
            L.append(f"- {kind.upper()} {y}: " + " / ".join(tried))
    if congress:
        L += ["", "## Changes Congress made to the President's proposal (thousand pesos)", "",
              "| Year | Proposed (NEP) | Enacted (GAA) | Added lines | Increases | Cuts | Removed lines |", "|---|---|---|---|---|---|---|"]
        for y, c in sorted(congress.items()):
            L.append(f"| {y} | {c['nep_total']:,} | {c['gaa_total']:,} | {c['added']:,} ({c['added_n']:,}) | {c['up']:,} ({c['up_n']:,}) | "
                     f"{c['down']:,} ({c['down_n']:,}) | {c['removed']:,} ({c['removed_n']:,}) |")
    L += ["", "## Log", "", "```"] + LOG + ["```", ""]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "REPORT.md").write_text("\n".join(L))


if __name__ == "__main__":
    sys.exit(main())
