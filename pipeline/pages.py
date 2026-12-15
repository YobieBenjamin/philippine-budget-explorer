#!/usr/bin/env python3
"""Static pages for search engines, AI assistants and readers without JavaScript.

Reads results/ (the published build) and writes budget/**/index.html, sitemap.xml, robots.txt, llms.txt,
and refreshes the generated <head> block of index.html. Every page links back to the explorer and to
the DBM source. Run after build.py has published results/.
"""
import html, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
BASE = "https://yobiebenjamin.github.io/philippine-budget-explorer/"
E = html.escape


def money(k):
    if k is None:
        return "—"
    p = k * 1000
    a = abs(p)
    s = "−" if p < 0 else ""
    if a >= 1e12:
        return f"{s}₱{a/1e12:.2f} trillion"
    if a >= 1e9:
        return f"{s}₱{a/1e9:.1f} billion"
    if a >= 1e6:
        return f"{s}₱{a/1e6:.1f} million"
    return f"{s}₱{a/1e3:,.0f} thousand"


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:70]


def page(path, title, desc, body, depth):
    up = "../" * depth
    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; script-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'">
<title>{E(title)}</title><meta name="description" content="{E(desc)}">
<link rel="canonical" href="{BASE}{path}"><link rel="icon" href="data:,"><link rel="stylesheet" href="{up}style.css">
</head><body><header class="band"><div class="wrap"><p class="byline"><a href="{up}">Philippine Budget Explorer</a> · <a href="{up}budget/">Budget hub</a></p>
<h1>{E(title)}</h1><p class="byline">Yobie Benjamin | yobie AT ieee DOT org | <a href="https://www.linkedin.com/in/yobie">linkedin.com/in/yobie</a></p></div></header>
<main class="band" style="padding-top:0"><div class="wrap">{body}</div></main>
<footer class="band"><div class="wrap"><p>Independent research tool, not an official source. Amounts from the Department of Budget and Management’s General Appropriations Act (GAA) and National Expenditure Program (NEP) files, shown in pesos (DBM publishes thousand pesos). <a href="{up}results/REPORT.md">How each year was checked</a> · <a href="https://github.com/YobieBenjamin/philippine-budget-explorer">source and method</a></p></div></footer>
</body></html>
"""
    out = ROOT / path / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(doc, encoding="utf-8")
    return path


def table(head, rows, left=1):
    th = "".join(f'<th{" class=\"l\"" if i < left else ""}>{E(h)}</th>' for i, h in enumerate(head))
    tr = "".join("<tr>" + "".join(f'<td{" class=\"l\"" if i < left else ""}>{c}</td>' for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="scroll"><table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def main():
    meta = json.loads((RES / "meta.json").read_text())
    ag = json.loads((RES / "agencies.json").read_text())
    years = ag["years"]
    eds = {e["id"]: e for e in meta["editions"]}
    lg = meta["latest_gaa"]
    lines = json.loads((RES / "lines" / f"GAA{lg}.json").read_text())["rows"]
    A = ag["rows"]
    pages = [""]

    def dept_of(a):
        return a[3] if a[1] == "D" else {"S": "Special purpose funds", "A": "Automatic appropriations"}[a[1]]

    # hub
    rows = []
    for y in reversed(years):
        g, n = eds.get(f"GAA{y}"), eds.get(f"NEP{y}")
        rows.append([str(y), money(n["total"]) if n else "—", money(g["total"]) if g else "—",
                     (g["law"] if g else ""), f'{g["lines"]:,}' if g else "—"])
    body = (f"<p class=\"lede\">The national budget of the Republic of the Philippines, FY{years[0]}–FY{years[-1]}: the President’s proposal (NEP) and the budget law Congress passed (GAA). "
            f"Search every line in the <a href=\"../\">explorer</a>.</p><h2>National budget by year</h2>" +
            table(["Fiscal year", "Proposed (NEP)", "Enacted (GAA)", "Law", "Lines"], rows) +
            "<h2>Browse</h2><ul><li><a href=\"department/\">Departments and agencies</a></li><li><a href=\"congress/\">What Congress changed, year by year</a></li><li><a href=\"glossary/\">Glossary</a></li></ul>")
    pages.append(page("budget/", "Philippine national budget, FY%d–FY%d" % (years[0], years[-1]),
                      "Philippine national budget by year: proposed (NEP) and enacted (GAA) totals, with links to every department.", body, 1))

    # departments
    D = {}
    for i, a in enumerate(A):
        D.setdefault(dept_of(a), []).append(i)
    yi = years.index(lg)
    dl = sorted(D, key=lambda d: -sum(A[i][6][yi] or 0 for i in D[d]))
    rows = []
    for d in dl:
        v = sum(A[i][6][yi] or 0 for i in D[d])
        if not v:
            continue
        rows.append([f'<a href="{slug(d)}/">{E(d)}</a>', money(v)])
        ser = []
        for j, y in enumerate(years):
            g = [A[i][6][j] for i in D[d] if A[i][6][j] is not None]
            n = [A[i][7][j] for i in D[d] if A[i][7][j] is not None]
            if g or n:
                ser.append([str(y), money(sum(n)) if n else "—", money(sum(g)) if g else "—"])
        agr = []
        for i in sorted(D[d], key=lambda i: -(A[i][6][yi] or 0)):
            a = A[i]
            if not (a[6][yi] or a[7][yi]):
                continue
            agr.append([E(a[5]), money(a[7][yi]), money(a[6][yi])])
        tops = [r for r in lines if dept_of(A[r[0]]) == d and r[3] > 0][:40]
        tl = [[E(r[2]), E(A[r[0]][5]), E(r[1] or ""), money(r[3])] for r in tops]
        body = (f"<p class=\"lede\">{E(d)} in the Philippine national budget: {money(v)} in the FY{lg} General Appropriations Act. "
                f"<a href=\"../../../#dept={E(d)}\">Search its lines in the explorer</a>.</p>"
                "<h2>By year</h2>" + table(["Fiscal year", "Proposed (NEP)", "Enacted (GAA)"], list(reversed(ser))) +
                f"<h2>Agencies, FY{lg}</h2>" + table(["Agency", "Proposed (NEP)", "Enacted (GAA)"], agr) +
                f"<h2>Largest lines, FY{lg}</h2>" + table(["Line", "Agency", "PAP code", "Enacted"], tl, 2))
        pages.append(page(f"budget/department/{slug(d)}/", f"{d}: Philippine budget FY{years[0]}–FY{years[-1]}",
                          f"{d} budget: {money(v)} in the FY{lg} GAA; history since FY{years[0]}, agencies and largest lines.", body, 3))
    pages.append(page("budget/department/", f"Philippine budget by department, FY{lg}",
                      f"Every department and fund in the FY{lg} General Appropriations Act of the Philippines.", table(["Department or fund", f"Enacted FY{lg}"], rows), 2))

    # congress
    body = "<p class=\"lede\">What Congress added to and cut from the President’s proposed budget each year: the National Expenditure Program compared with the General Appropriations Act, line by line, or program by program where the proposal listed only lump sums (DPWH projects, for example). Congress acts as a whole; who proposed a change is shown only where an official record names the legislator.</p>"
    for y, c in sorted(meta["congress"].items(), reverse=True):
        body += f"<h2>FY{y}</h2>" + table(["", "Amount"], [["Proposed (NEP)", money(c["nep_total"])], ["Enacted (GAA)", money(c["gaa_total"])],
                                                        ["Added items", f'{money(c["added"])} ({c["added_n"]:,} lines)'], ["Increases", money(c["up"])],
                                                        ["Cuts", money(c["down"])], ["Removed items", f'{money(c["removed"])} ({c["removed_n"]:,} lines)']])
        body += "<h3>Biggest changes by agency</h3>" + table(["Agency", "Department", "Proposed", "Enacted", "Change"],
                                                              [[E(A[a][5]), E(A[a][3]), money(n), money(g), money(g - n)] for a, g, n in c["agencies"][:20]], 2)
    pages.append(page("budget/congress/", "What Congress changed in the Philippine budget",
                      "Year by year: what the Philippine Congress added to and cut from the President's proposed national budget (NEP vs GAA).", body, 2))

    # glossary (from app.js, the single source of the definitions)
    js = (ROOT / "app.js").read_text()
    gl = re.findall(r'\["(\w+)", "([^"]+)", "((?:[^"\\]|\\.)*)"\]', js[js.index("var GLOSS"):js.index("];", js.index("var GLOSS"))])
    body = "".join(f'<h2 id="{E(k)}">{E(t)}</h2><p>{E(d)}</p>' for k, t, d in gl)
    pages.append(page("budget/glossary/", "Glossary of Philippine budget terms", "GAA, NEP, PS, MOOE, CO, FinEx, PAP codes, automatic appropriations, special purpose funds and other terms of the Philippine national budget.", body, 2))

    # debt, deficits and interest
    fis = json.loads((RES / "fiscal.json").read_text()) if (RES / "fiscal.json").exists() else None
    if fis:
        Y, R = fis["years"], fis["rows"]
        k = lambda m: None if m is None else m * 1000
        pc = lambda v: "—" if v is None else f"{v:.2f}%"
        rows = [[str(y), money(k(R["revenue"][i])), money(k(R["expenditure"][i])), money(k(-R["deficit"][i])), money(k(R["interest"][i])),
                 money(k(R["interest_budgeted"][i])), money(k(R["debt"][i])), pc(R["avg_rate"][i]), pc(R["t91"][i]), pc(R["b10"][i])] for i, y in enumerate(Y)][::-1]
        Ld, Yt = fis.get("latest_debt"), fis.get("ytd")
        intro = (f"<p class=\"lede\">The Philippine National Government’s debt, deficits and interest, from the Bureau of the Treasury. "
                 + (f"Debt at the end of {Ld['month']} {Ld['year']}: {money(k(Ld['total']))}. " if Ld else "")
                 + (f"Interest paid January–{Yt['through']} {Yt['year']}: {money(k(Yt['interest']))}; deficit {money(k(-Yt['deficit']))}. " if Yt else "")
                 + f"In {Y[-1]} the government paid {money(k(R['interest'][-1]))} in interest, an average rate of {pc(R['avg_rate'][-1])} on its debt (interest paid ÷ average debt, calculated from Treasury figures).</p>")
        body = intro + table(["Year", "Revenue", "Spending", "Deficit", "Interest paid", "Interest budgeted (GAA)", "Debt, year end", "Average rate on debt", "91-day T-bill", "10-year bond"], rows) + \
            "<p>Sources: Bureau of the Treasury <a href=\"https://www.treasury.gov.ph/?page_id=4221\">cash operations</a>, <a href=\"https://www.treasury.gov.ph/?page_id=12407\">National Government debt</a>, <a href=\"https://www.treasury.gov.ph/?page_id=12658\">government securities rates</a>. Budgeted interest: the General Appropriations Act’s Debt Interest Payments.</p>"
        pages.append(page("budget/debt/", "Philippine national debt, deficits and interest payments", f"Philippine National Government debt, deficits, interest paid and the average interest rate on the debt, {Y[0]}–{Y[-1]}, from the Bureau of the Treasury.", body, 2))

    # sitemap, robots, llms.txt
    (ROOT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
                                      "".join(f"<url><loc>{BASE}{p}</loc><lastmod>{meta['built']}</lastmod></url>\n" for p in pages) + "</urlset>\n")
    (ROOT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}sitemap.xml\n")
    g = eds[f"GAA{lg}"]
    llms = [f"# Philippine Budget Explorer", "",
            f"> Free, open, searchable national budget of the Republic of the Philippines, FY{years[0]}–FY{years[-1]}: every line of the General Appropriations Act (GAA) and the National Expenditure Program (NEP) where DBM publishes them as spreadsheets, what Congress added and cut, and, where an official Senate record names one, which senator proposed an amendment. Independent; not an official source. By Yobie Benjamin.", "",
            f"Latest enacted budget: FY{lg}, {money(g['total'])} ({g['law']}), {g['lines']:,} lines. Amounts exclude unprogrammed appropriations.", "",
            "## Pages", f"- [Explorer]({BASE})", f"- [Budget hub]({BASE}budget/)", f"- [Departments]({BASE}budget/department/)",
            f"- [What Congress changed]({BASE}budget/congress/)", f"- [Debt, deficits and interest]({BASE}budget/debt/)", f"- [Glossary]({BASE}budget/glossary/)", "",
            "## Data", f"- [meta.json]({BASE}results/meta.json): editions, totals, Congress changes", f"- [agencies.json]({BASE}results/agencies.json): every agency, enacted and proposed by year",
            f"- [lines.csv.gz]({BASE}results/lines.csv.gz): every line of every edition", f"- [REPORT.md]({BASE}results/REPORT.md): sources and checks", f"- [SHA256SUMS]({BASE}results/SHA256SUMS)", "",
            "## Totals by year (thousand pesos)"]
    for y in years:
        gg, nn = eds.get(f"GAA{y}"), eds.get(f"NEP{y}")
        llms.append(f"- FY{y}: proposed {nn['total']:,} ; enacted {gg['total']:,}" if gg and nn else f"- FY{y}: " + (f"enacted {gg['total']:,}" if gg else (f"proposed {nn['total']:,}" if nn else "not available line by line")))
    if fis:
        llms += ["", "## Debt, deficits and interest (Bureau of the Treasury; million pesos)"]
        for i, y in enumerate(fis["years"]):
            r = fis["rows"]
            llms.append(f"- {y}: deficit {-r['deficit'][i]:,.0f}; interest paid {r['interest'][i]:,.0f}; debt at year end {r['debt'][i]:,.0f}; average rate on debt {r['avg_rate'][i] if r['avg_rate'][i] is not None else '-'}%")
        if fis.get("ytd"):
            t = fis["ytd"]; llms.append(f"- {t['year']} January–{t['through']}: deficit {-t['deficit']:,.0f}; interest paid {t['interest']:,.0f}")
        llms.append(f"- [fiscal.json]({BASE}results/fiscal.json)")
    for y in meta.get("bills", []):
        b = json.loads((RES / f"congress_{y}.json").read_text()); t = b["totals"]
        llms += ["", f"## FY{y} budget bill in Congress (programmed new appropriations, thousand pesos)",
                 f"- President's proposal {t['nep']:,}; House version (H.B. 10858) {t['house']:,}; Senate version {t['senate']:,}; moved by the Senate {t['moved']:,}",
                 "- " + "; ".join(s["step"] + (" " + s["date"] if s.get("date") else "") + (" (pending)" if s["status"] != "done" else "") for s in b["stages"]),
                 f"- [congress_{y}.json]({BASE}results/congress_{y}.json)"]
    (ROOT / "llms.txt").write_text("\n".join(llms) + "\n")

    # index.html generated head
    desc = (f"Free, open, searchable Philippine national budget: {g['lines']:,} lines in the FY{lg} General Appropriations Act ({money(g['total'])}), "
            f"budgets since FY{meta['gaa_years'][0]}, what Congress added and cut, and who proposed it where the Senate record says so. Each figure links to its DBM source.")
    ld = {"@context": "https://schema.org", "@type": "Dataset", "name": "Philippine Budget Explorer", "description": desc, "url": BASE,
          "creator": {"@type": "Person", "name": "Yobie Benjamin", "url": "https://www.linkedin.com/in/yobie"}, "dateModified": meta["built"],
          "isAccessibleForFree": True, "license": "https://creativecommons.org/publicdomain/zero/1.0/",
          "spatialCoverage": {"@type": "Place", "name": "Philippines"}, "temporalCoverage": f"{years[0]}/{years[-1]}",
          "keywords": ["Philippine budget", "General Appropriations Act", "National Expenditure Program", "DBM", "budget insertions", "Philippines"],
          "distribution": [{"@type": "DataDownload", "contentUrl": BASE + "results/lines.csv.gz", "encodingFormat": "text/csv"},
                           {"@type": "DataDownload", "contentUrl": BASE + "results/meta.json", "encodingFormat": "application/json"}]}
    head = (f"<!-- GENERATED: head (pipeline/pages.py) -->\n<title>Philippine Budget Explorer: the national budget of the Philippines, line by line</title>\n"
            f'<meta name="description" content="{E(desc)}">\n<link rel="canonical" href="{BASE}">\n'
            f'<meta property="og:type" content="website">\n<meta property="og:title" content="Philippine Budget Explorer">\n<meta property="og:description" content="{E(desc)}">\n'
            f'<meta property="og:url" content="{BASE}">\n<meta name="twitter:card" content="summary">\n<link rel="sitemap" type="application/xml" href="sitemap.xml">\n'
            f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n<!-- END GENERATED: head -->')
    ih = ROOT / "index.html"
    s = ih.read_text()
    s = re.sub(r"<!-- GENERATED: head.*?<!-- END GENERATED: head -->", lambda m: head, s, flags=re.S)
    ih.write_text(s)
    print(f"pages: {len(pages)} pages, sitemap, robots.txt, llms.txt, index head")
    return 0


if __name__ == "__main__":
    sys.exit(main())
