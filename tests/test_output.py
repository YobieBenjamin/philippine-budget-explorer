#!/usr/bin/env python3
"""Structural checks on a build (output/ or results/). Exit 1 on any failure; the build is then not published."""
import json, sys
from pathlib import Path

d = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
fail = []
meta = json.loads((d / "meta.json").read_text())
ag = json.loads((d / "agencies.json").read_text())
years = ag["years"]
eds = {e["id"]: e for e in meta["editions"]}
if meta["default_edition"] not in eds:
    fail.append("default edition missing")
for e in meta["editions"]:
    p = d / "lines" / f"{e['id']}.json"
    if not p.exists():
        fail.append(f"{e['id']}: lines file missing"); continue
    L = json.loads(p.read_text())
    s = sum(r[3] for r in L["rows"])
    if abs(s - e["total"]) > max(50, 1e-6 * e["total"]):
        fail.append(f"{e['id']}: lines add up to {s:,} not {e['total']:,}")
    k = 6 if e["kind"] == "gaa" else 7
    a = sum((r[k][years.index(e["year"])] or 0) for r in ag["rows"])
    if abs(a - e["total"]) > max(50, 1e-6 * e["total"]):
        fail.append(f"{e['id']}: agencies add up to {a:,} not {e['total']:,}")
    for r in L["rows"]:
        if r[12] is not None and not (0 <= r[12] < len(L["groups"])):
            fail.append(f"{e['id']}: bad group index"); break
for y, c in meta["congress"].items():
    net = c["added"] + c["up"] - c["down"] - c["removed"]
    real = c["gaa_total"] - c["nep_total"]
    if abs(net - real) > max(1000, 0.001 * c["gaa_total"]):
        fail.append(f"Congress FY{y}: changes add to {net:,} but enacted minus proposed is {real:,}")
fp = d / "fiscal.json"
if fp.exists():
    f = json.loads(fp.read_text())
    n = len(f["years"])
    for k, v in f["rows"].items():
        if len(v) != n:
            fail.append(f"fiscal: {k} has {len(v)} values for {n} years")
    for i, y in enumerate(f["years"]):
        r = f["rows"]
        if r["revenue"][i] is not None and abs(r["revenue"][i] - r["expenditure"][i] - r["deficit"][i]) > 2:
            fail.append(f"fiscal {y}: revenue - spending != deficit")
        if r["avg_rate"][i] is not None and not 0.5 <= r["avg_rate"][i] <= 20:
            fail.append(f"fiscal {y}: average rate {r['avg_rate'][i]}")
for y in meta.get("bills", []):
    b = json.loads((d / f"congress_{y}.json").read_text())
    C = {c: i for i, c in enumerate(b["cols"])}
    if "nep" in C or "agency_index" in C or "stages" in b:
        fail.append(f"bill FY{y}: carries data that is not from the checked documents")
    for k in ("house", "senate"):
        if k in b["totals"]:
            s = sum(r[C[k]] for r in b["rows"]) + sum(r[C[k]] for r in b["excluded"])
            if abs(s - b["totals"][k]) > 50:
                fail.append(f"bill FY{y}: {k} rows add to {s:,} not {b['totals'][k]:,}")
    if any(abs(r[C["house"]] + r[C["net"]] - r[C["senate"]]) > 2 or abs(r[C["increase"]] + r[C["decrease"]] - r[C["net"]]) > 2 for r in b["rows"]):
        fail.append(f"bill FY{y}: a row does not add up")
if fail:
    print("OUTPUT CHECKS FAILED:\n  " + "\n  ".join(fail)); sys.exit(1)
print(f"output checks passed: {len(eds)} editions, {len(ag['rows'])} agencies, Congress changes balance for {len(meta['congress'])} years")
