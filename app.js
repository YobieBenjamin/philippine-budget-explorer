/* Philippine Budget Explorer: the page. Data come only from this site's results/ folder (built by
   pipeline/build.py from DBM files). Every string from the data is escaped before display. */
(function () {
  "use strict";
  var S = window.PHBSearch;
  var $ = function (id) { return document.getElementById(id); };
  var RESULTS = "results/";
  var META, AG, HIST, AM, FIS = null, BILL = null, ED = null, LINES = null, GROUPS = [], DOCS = null, histIdx = null;
  var state = { e: "", q: "", dept: "", chg: "", reg: "", cls: "", sort: "rel", n: 50 };
  var REGIONS = { "00": "Nationwide", "01": "Region I – Ilocos", "02": "Region II – Cagayan Valley", "03": "Region III – Central Luzon",
    "04": "Region IV-A – CALABARZON", "05": "Region V – Bicol", "06": "Region VI – Western Visayas", "07": "Region VII – Central Visayas",
    "08": "Region VIII – Eastern Visayas", "09": "Region IX – Zamboanga Peninsula", "10": "Region X – Northern Mindanao", "11": "Region XI – Davao",
    "12": "Region XII – SOCCSKSARGEN", "13": "NCR – Metro Manila", "14": "CAR – Cordillera", "15": "ARMM", "16": "Region XIII – Caraga",
    "17": "MIMAROPA", "18": "Negros Island Region", "19": "BARMM", "*": "Several regions" };
  var CLS = { D: "Departments and agencies", S: "Special purpose funds", A: "Automatic appropriations" };
  var CHG = { added: "Added by Congress", up: "Increased by Congress", down: "Cut by Congress", removed: "Removed by Congress" };
  var GLOSS = [
    ["gaa", "General Appropriations Act (GAA)", "The national budget law for one year, passed by Congress and signed (with any vetoes) by the President. Its amounts are the most each agency may commit for the purposes listed. This site shows the GAA as enacted, excluding unprogrammed appropriations (standby spending that needs extra revenue or loans before it can be used)."],
    ["nep", "National Expenditure Program (NEP)", "The President's proposed budget, prepared by DBM and submitted to Congress after the State of the Nation Address. Comparing it with the GAA shows what Congress changed."],
    ["added", "Added by Congress", "An item in the enacted GAA that was not in the President's NEP, or a group of items whose program had no money in the NEP. It says nothing about who added it: Congress as a whole passed it. Where a Senate record names a senator who proposed an amendment for the agency, it is listed separately under ‘Who proposed it’."],
    ["removed", "Removed by Congress", "An item the President proposed (NEP) that does not appear in the enacted GAA."],
    ["group", "Compared as a group", "For some agencies, notably DPWH, the NEP spreadsheet lists lump-sum programs that the GAA then splits into thousands of named projects. Those are compared program by program (lines sharing the first digits of their PAP code) instead of line by line, so a project is not called ‘added’ only because the NEP did not name it."],
    ["ps", "Personnel Services (PS)", "Salaries, wages, allowances and other pay and benefits of government employees."],
    ["mooe", "Maintenance and Other Operating Expenses (MOOE)", "Running costs: supplies, utilities, travel, rent, repairs, training, subsidies and grants, and similar."],
    ["finex", "Financial Expenses (FinEx)", "Interest, bank charges and other financing costs."],
    ["co", "Capital Outlays (CO)", "Spending on assets that last more than a year: roads, buildings, flood control, equipment, vehicles, land."],
    ["pap", "PAP code", "Program/Activity/Project code under DBM's Program Expenditure Classification (PREXC), 15 digits. The first digits name the program, the rest the activity or project. Codes are stable from FY2020; earlier years are matched by agency and name."],
    ["auto", "Automatic appropriations", "Spending authorised by standing laws rather than the yearly budget law, such as interest on the national debt, the National Tax Allotment to local governments and the Bangsamoro block grant. They are counted in the budget total."],
    ["spf", "Special purpose funds", "Funds held for specific purposes and released to agencies during the year: the Miscellaneous Personnel Benefits Fund, Pension and Gratuity Fund, Calamity Fund, Contingent Fund, AFP Modernization and others. DBM lists them as ‘New General Appropriations’ outside the departments."],
    ["unit", "Thousand pesos", "DBM publishes every amount in thousands of pesos. This site shows them as pesos (₱1.2 billion = 1,200,000 thousand pesos)."],
    ["region", "Region", "The region DBM codes for the line. Shown only when one region holds at least 90% of the line's money; otherwise ‘several regions’."],
    ["veto", "Veto", "The President may veto individual items of the budget law. DBM's GAA files show the law after vetoes."],
    ["programmed", "Programmed appropriations", "The money the budget law gives agencies outright, item by item. Unprogrammed appropriations are standby items that may be spent only if extra revenue or loans come in. Automatic appropriations (debt interest, the LGU share of national taxes and others) are authorized by standing laws and are not voted on each year."],
    ["deficit", "Deficit", "How much the National Government spent above what it collected in a year (Bureau of the Treasury cash operations). It is financed by borrowing, at home (domestic) and abroad (external)."],
    ["debt", "Outstanding debt", "Everything the National Government owes at a date: Treasury bills and bonds, loans and other debt, at home and abroad, valued in pesos at that date's exchange rate. It excludes debts the government only guarantees."],
    ["interest", "Interest payments", "Interest the National Government actually paid on its debt in the year (Bureau of the Treasury). The budget law's ‘Debt Interest Payments’ is the amount set aside in advance; it is an automatic appropriation."],
    ["avgrate", "Average interest rate on the debt", "Interest paid in a year divided by the average of the debt at the start and the end of that year. The Treasury does not publish this rate; this site calculates it from the Treasury's own figures. It moves slowly, because most debt was borrowed years earlier at the rates of the time."],
    ["tbill", "Treasury bill and bond rates", "The weighted average interest rate the government agreed to pay at its auctions of new Treasury bills (91, 182, 364 days) and bonds (10 years), as published by the Bureau of the Treasury. They show what new borrowing costs."],
    ["howto", "How to read a budget line", "Each line shows its description, the agency and department, the amount, and how it compares with the other document for the same year: for a GAA year, the President's proposal; for an NEP year, the previous year's enacted budget. Select a line to see its split by expense class (PS, MOOE, FinEx, CO), its history since FY2016 where it can be traced, and the DBM file it came from."]
  ];

  /* ------------------------------------------------------------------ helpers */
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function safeUrl(u) { return /^https?:\/\//i.test(String(u || "")) ? String(u) : ""; }
  function money(k, short) { /* k in thousand pesos */
    if (k == null) return "—";
    var p = k * 1000, a = Math.abs(p), s = p < 0 ? "−" : "";
    if (a >= 1e12) return s + "₱" + (a / 1e12).toFixed(a >= 1e13 ? 1 : 2) + (short ? "T" : " trillion");
    if (a >= 1e9) return s + "₱" + (a / 1e9).toFixed(a >= 1e11 ? 0 : 1) + (short ? "B" : " billion");
    if (a >= 1e6) return s + "₱" + (a / 1e6).toFixed(a >= 1e8 ? 0 : 1) + (short ? "M" : " million");
    if (a >= 1e3) return s + "₱" + Math.round(a / 1e3) + "K";
    return s + "₱" + Math.round(a);
  }
  function signed(k) { return (k > 0 ? "+" : "") + money(k, true); }
  function pct(a, b) { return b ? ((a - b) / b * 100) : null; }
  function gq(id) { return '<a class="gq" href="#glossary/' + id + '" data-g="' + id + '" aria-label="What is this?">?</a>'; }
  function getJSON(p) { return fetch(RESULTS + p, { credentials: "omit" }).then(function (r) { if (!r.ok) throw new Error(p + " " + r.status); return r.json(); }); }
  function agName(i) { var a = AG.rows[i]; return a ? a[5] : ""; }
  function deptName(i) { var a = AG.rows[i]; return a ? a[3] : ""; }
  function deptShort(i) { var d = deptName(i); var m = /\(([^)]+)\)\s*$/.exec(d); return m ? m[1] : d; }
  function edition(id) { return META.editions.filter(function (e) { return e.id === id; })[0]; }
  function edLabel(e) { return e.kind === "gaa" ? "FY" + e.year + " budget law (GAA)" : "FY" + e.year + " President's proposal (NEP)" + (e.enacted ? "" : " — before Congress"); }
  function cmpLabel(e) { return e && e.compare ? (e.kind === "gaa" ? "proposed (NEP)" : "FY" + (e.year - 1) + " enacted") : ""; }
  function yi(y) { return AG.years.indexOf(y); }

  /* ------------------------------------------------------------------ state in the URL fragment */
  function readHash() {
    var h = location.hash.replace(/^#/, "");
    if (/^glossary/.test(h)) return;
    h.split("&").forEach(function (kv) {
      var p = kv.split("="), k = p[0], v = decodeURIComponent((p[1] || "").replace(/\+/g, " ")).slice(0, 200);
      if (k === "e" && /^(GAA|NEP)\d{4}$/.test(v)) state.e = v;
      else if (k === "q") state.q = v;
      else if (k === "dept" && /^[\w\s(),.&'-]{0,120}$/.test(v)) state.dept = v;
      else if (k === "chg" && (v === "" || CHG[v] || v === "any")) state.chg = v;
      else if (k === "reg" && (v === "" || REGIONS[v])) state.reg = v;
      else if (k === "cls" && (v === "" || CLS[v])) state.cls = v;
      else if (k === "sort" && /^(rel|size|chg|chgp|name)$/.test(v)) state.sort = v;
    });
  }
  function writeHash() {
    var p = [];
    if (state.e && state.e !== META.default_edition) p.push("e=" + state.e);
    ["q", "dept", "chg", "reg", "cls"].forEach(function (k) { if (state[k]) p.push(k + "=" + encodeURIComponent(state[k])); });
    if (state.sort !== "rel") p.push("sort=" + state.sort);
    history.replaceState(null, "", p.length ? "#" + p.join("&") : location.pathname + location.search);
  }

  /* ------------------------------------------------------------------ loading */
  function boot() {
    readHash();
    Promise.all([getJSON("meta.json"), getJSON("agencies.json"), getJSON("history.json"), getJSON("amendments.json").catch(function () { return { rows: [] }; }), getJSON("fiscal.json").catch(function () { return null; })]).then(function (r) {
      var by = r[0].bills || [];
      return by.length ? getJSON("congress_" + by[by.length - 1] + ".json").then(function (b) { r.push(b); return r; }, function () { return r; }) : r;
    })
      .then(function (r) {
        META = r[0]; AG = r[1]; HIST = r[2]; AM = r[3]; FIS = r[4]; BILL = r[5] || null;
        if (!state.e || !edition(state.e)) state.e = META.default_edition;
        $("built").textContent = "data built " + META.built;
        var sel = $("ed");
        META.editions.slice().sort(function (a, b) { return b.year - a.year || (a.kind === "nep" ? -1 : 1); }).forEach(function (e) {
          var o = document.createElement("option"); o.value = e.id; o.textContent = edLabel(e); sel.appendChild(o);
        });
        sel.value = state.e;
        sel.onchange = function () { state.e = sel.value; state.n = 50; loadEdition(); };
        renderHistory(); renderAbout(); renderDebt(); renderBill();
        return loadEdition();
      })
      .catch(function (err) { $("headline").textContent = "The budget data could not be loaded (" + err.message + "). Try again later."; });
  }
  function loadEdition() {
    ED = edition(state.e);
    $("ed").value = ED.id;
    $("ednote").textContent = ED.kind === "nep" && !ED.enacted ? "Proposed; Congress has not enacted it yet." : "";
    $("headline").textContent = "Loading " + edLabel(ED) + "…";
    return getJSON("lines/" + ED.id + ".json").then(function (d) {
      LINES = d.rows; GROUPS = d.groups || []; DOCS = null;
      renderHeader(); renderFacets(); renderDepts(); renderCongress(); search(); writeHash();
    });
  }
  function docs() {
    if (DOCS) return DOCS;
    DOCS = LINES.map(function (r) {
      var extra = agName(r[0]) + " " + deptName(r[0]) + " " + (r[9] || "") + " " + (REGIONS[reg(r)] || "");
      var g = r[12] != null && GROUPS[r[12]] ? GROUPS[r[12]][2] : "";
      return S.prep(r[2], extra + " " + g, r[1]);
    });
    return DOCS;
  }

  /* ------------------------------------------------------------------ header */
  function renderHeader() {
    var e = ED, figs = [], y = e.year;
    var c = META.congress[String(y)];
    if (e.kind === "gaa") {
      $("headline").textContent = "The FY" + y + " budget law (" + (e.law || "GAA") + ") provides " + money(e.total) + " across " + e.lines.toLocaleString() + " lines" +
        (c ? ", after Congress moved " + money(c.added + c.up) + " into new items and increases and took " + money(c.down + c.removed) + " out of what the President proposed." : ".");
      if (e.note) $("headline").textContent += " Note: " + e.note;
      if (e.scope === "new") $("headline").textContent += " DBM's spreadsheet for this year lists new appropriations only; automatic appropriations (debt interest, the internal revenue allotment) make up the rest of the law's " + money(e.law_total) + ".";
      figs.push(["Enacted, FY" + y + (e.scope === "new" ? " (new appropriations)" : ""), money(e.total, true), "gaa"]);
      if (c) {
        figs.push(["President proposed (NEP)", money(c.nep_total, true), "nep"]);
        figs.push(["Added by Congress", money(c.added, true), "added", true]);
        figs.push(["Increases", money(c.up, true), "added"]);
        figs.push(["Cuts and removals", money(c.down + c.removed, true), "removed"]);
      }
      var nx = edition("NEP" + (y + 1));
      if (nx) figs.push(["Proposed for FY" + (y + 1), money(nx.total, true), "nep"]);
    } else {
      var prev = edition("GAA" + (y - 1));
      $("headline").textContent = "The President's proposed FY" + y + " budget (NEP) asks for " + money(e.total) + (prev ? ", " + signed(e.total - prev.total) + " (" + pct(e.total, prev.total).toFixed(1) + "%) from the FY" + (y - 1) + " budget law." : ".") +
        (e.enacted ? "" : " Congress is still deliberating it.");
      figs.push(["Proposed, FY" + y, money(e.total, true), "nep"]);
      if (prev) { figs.push(["Enacted, FY" + (y - 1), money(prev.total, true), "gaa"]); figs.push(["Change", signed(e.total - prev.total), "unit", true]); }
      var en = edition("GAA" + y); if (en) figs.push(["Enacted, FY" + y, money(en.total, true), "gaa"]);
    }
    var auto = 0, spf = 0;
    AG.rows.forEach(function (a) { var v = (e.kind === "gaa" ? a[6] : a[7])[yi(y)] || 0; if (a[1] === "A") auto += v; if (a[1] === "S") spf += v; });
    figs.push(["Automatic appropriations", money(auto, true), "auto"]);
    $("figs").innerHTML = figs.map(function (f) { return '<div class="fig' + (f[3] ? " red" : "") + '"><b>' + esc(f[1]) + "</b><span>" + esc(f[0]) + gq(f[2]) + "</span></div>"; }).join("");
    $("figsrc").innerHTML = "Source: Department of Budget and Management, " + esc(edLabel(e)) + " (" + esc(e.source) + "). Amounts exclude unprogrammed appropriations. " +
      '<a href="results/REPORT.md">How each year was checked</a>.';
  }

  /* ------------------------------------------------------------------ facets and search */
  function renderFacets() {
    var depts = {}, regs = {};
    LINES.forEach(function (r) { depts[deptName(r[0])] = 1; if (reg(r)) regs[reg(r)] = 1; });
    var dl = Object.keys(depts).sort();
    if (state.dept && !depts[state.dept]) state.dept = "";
    var hasCmp = !!ED.compare;
    var html = '<label>Department<select id="f-dept"><option value="">All</option>' + dl.map(function (d) { return "<option" + (d === state.dept ? " selected" : "") + ">" + esc(d) + "</option>"; }).join("") + "</select></label>" +
      '<label>Kind<select id="f-cls"><option value="">All</option>' + Object.keys(CLS).map(function (k) { return '<option value="' + k + '"' + (k === state.cls ? " selected" : "") + ">" + CLS[k] + "</option>"; }).join("") + "</select></label>" +
      '<label>Region<select id="f-reg"><option value="">All</option>' + Object.keys(REGIONS).filter(function (k) { return regs[k]; }).map(function (k) { return '<option value="' + k + '"' + (k === state.reg ? " selected" : "") + ">" + REGIONS[k] + "</option>"; }).join("") + "</select></label>";
    if (hasCmp && ED.kind === "gaa") html += '<label>Congress<select id="f-chg"><option value="">Any line</option><option value="any"' + (state.chg === "any" ? " selected" : "") + ">Any change</option>" +
      Object.keys(CHG).map(function (k) { return '<option value="' + k + '"' + (k === state.chg ? " selected" : "") + ">" + CHG[k] + "</option>"; }).join("") + "</select></label>";
    else state.chg = "";
    $("facets").innerHTML = html;
    [["f-dept", "dept"], ["f-cls", "cls"], ["f-reg", "reg"], ["f-chg", "chg"]].forEach(function (p) {
      var el = $(p[0]); if (el) el.onchange = function () { state[p[1]] = el.value; state.n = 50; search(); writeHash(); };
    });
    var chips = ["flood control", "4Ps", "PhilHealth", "classrooms", "confidential", "AFP modernization", "farm to market", "free college", "AKAP", "Bulacan"];
    $("chips").innerHTML = "Try: " + chips.map(function (c) { return '<button type="button">' + esc(c) + "</button>"; }).join("");
    Array.prototype.forEach.call($("chips").querySelectorAll("button"), function (b) { b.onclick = function () { $("q").value = b.textContent; state.q = b.textContent; state.n = 50; search(); writeHash(); }; });
    $("q").value = state.q; $("sort").value = state.sort;
  }
  function reg(r) { return r[8] && !(r[8] === "13" && /central office/i.test(r[9] || "")) ? r[8] : ""; }
  function delta(r) { return r[10] == null ? null : r[3] - r[10]; }
  function lineChange(r) {
    if (r[11]) return r[11];
    if (r[12] != null && GROUPS[r[12]]) { var g = GROUPS[r[12]]; return g[4] === 0 ? "added" : ""; }
    return "";
  }
  function filtered() {
    var P = state.q ? S.parse(state.q) : null, D = P ? docs() : null, out = [];
    for (var i = 0; i < LINES.length; i++) {
      var r = LINES[i];
      if (state.dept && deptName(r[0]) !== state.dept) continue;
      if (state.cls && AG.rows[r[0]][1] !== state.cls) continue;
      if (state.reg && reg(r) !== state.reg) continue;
      if (state.chg) {
        var c = lineChange(r);
        if (state.chg === "any" ? !c : c !== state.chg) continue;
      }
      var s = 1;
      if (P) { s = S.score(P, D[i]); if (!s) continue; }
      out.push([i, s]);
    }
    var sz = function (r) { return Math.max(r[3], r[10] || 0); };
    var by = {
      rel: function (a, b) { return b[1] - a[1] || sz(LINES[b[0]]) - sz(LINES[a[0]]); },
      size: function (a, b) { return sz(LINES[b[0]]) - sz(LINES[a[0]]); },
      chg: function (a, b) { return Math.abs(delta(LINES[b[0]]) || 0) - Math.abs(delta(LINES[a[0]]) || 0); },
      chgp: function (a, b) { var f = function (r) { return r[10] ? Math.abs((r[3] - r[10]) / r[10]) : (r[3] ? 1e9 : 0); }; return f(LINES[b[0]]) - f(LINES[a[0]]); },
      name: function (a, b) { return LINES[a[0]][2].localeCompare(LINES[b[0]][2]); }
    };
    out.sort(by[state.sort] || by.rel);
    return out;
  }
  var lastList = [];
  function search() {
    var list = filtered(); lastList = list;
    var any = state.q || state.dept || state.chg || state.reg || state.cls;
    $("results").hidden = false;
    var tot = 0, cmp = 0, grouped = false; list.forEach(function (x) { var r = LINES[x[0]]; tot += r[3]; if (r[10] != null) cmp += r[10]; else if (r[12] != null) grouped = true; });
    $("rh").textContent = any ? "In the budget" : "Largest lines";
    $("rsub").textContent = list.length.toLocaleString() + " lines · " + money(tot) + (ED.compare && !grouped ? " · " + cmpLabel(ED) + " " + money(cmp) : "");
    $("live").textContent = list.length + " lines found";
    var b = "";
    if (state.q && !list.length) b = '<p class="banner">No line matches “' + esc(state.q) + '” in ' + esc(edLabel(ED)) + ". Try fewer words, another spelling, or another year.</p>";
    if (state.chg && ED.kind === "gaa") b += '<p class="banner">“Added by Congress” means the item was not in the President’s proposal. It does not say which legislator added it ' + gq("added") + ". Senate records that name a senator are under ‘Who proposed it’ below.</p>";
    $("banner").innerHTML = b;
    var max = list.length ? Math.max.apply(null, list.slice(0, state.n).map(function (x) { var r = LINES[x[0]]; return Math.max(r[3], r[10] || 0); })) : 1;
    $("list").innerHTML = list.slice(0, state.n).map(function (x) { return rowHtml(x[0], max); }).join("") +
      (list.length > state.n ? '<button class="more" id="more" type="button">Show more (' + (list.length - state.n).toLocaleString() + " left)</button>" : "");
    Array.prototype.forEach.call($("list").querySelectorAll(".row.click"), function (el) {
      el.onclick = function (ev) { if (ev.target.closest("a")) return; openLine(+el.dataset.i); };
      el.onkeydown = function (ev) { if (ev.key === "Enter") openLine(+el.dataset.i); };
    });
    if ($("more")) $("more").onclick = function () { state.n += 100; search(); };
  }
  function tagHtml(c) {
    if (!c) return "";
    var cl = { added: "add", up: "add", down: "cut", removed: "rm" }[c];
    return '<span class="tag ' + cl + '">' + esc(CHG[c].replace(" by Congress", "").toUpperCase()) + "</span>";
  }
  function rowHtml(i, max) {
    var r = LINES[i], c = ED.kind === "gaa" ? lineChange(r) : "", d = delta(r);
    var meta = [agName(r[0]) === deptName(r[0]) ? "" : agName(r[0]), deptShort(r[0]), r[9] && r[9] !== "*" ? r[9] : "", reg(r) ? REGIONS[reg(r)] || "" : ""].filter(Boolean).map(esc).join(" · ");
    var cmp = "";
    if (r[10] != null) cmp = "<small>" + esc(cmpLabel(ED)) + " " + money(r[10], true) + (d ? ' <span class="delta ' + (d > 0 ? "up" : "dn") + '">' + signed(d) + "</span>" : "") + "</small>";
    else if (r[12] != null && GROUPS[r[12]]) {
      var g = GROUPS[r[12]];
      if (g[5] === 1 && g[4]) { var gd = g[3] - g[4]; cmp = "<small>" + esc(cmpLabel(ED)) + " " + money(g[4], true) + " for the program " + gq("group") + (gd ? ' <span class="delta ' + (gd > 0 ? "up" : "dn") + '">' + signed(gd) + "</span>" : "") + "</small>"; }
      else cmp = "<small>part of a program " + gq("group") + "</small>";
    }
    var w = max ? Math.max(0.4, r[3] / max * 100) : 0;
    return '<div class="row click" tabindex="0" role="button" data-i="' + i + '"><div><div class="n">' + tagHtml(c) + esc(r[2]) + '</div><div class="m">' + meta + (r[1] ? " · " + esc(r[1]) : "") + '</div></div>' +
      '<div class="v">' + money(r[3], true) + cmp + '</div><div class="track"><i style="width:' + w.toFixed(1) + '%"></i></div></div>';
  }

  /* ------------------------------------------------------------------ line dialog */
  function historyFor(r) {
    if (!histIdx) {
      histIdx = {};
      HIST.rows.forEach(function (h, j) { histIdx[h[0] + "|" + (h[1] || S.norm(h[2]))] = j; histIdx[h[0] + "|n|" + S.norm(h[2])] = j; });
    }
    var j = histIdx[r[0] + "|" + (r[1] || S.norm(r[2]))];
    if (j == null) j = histIdx[r[0] + "|n|" + S.norm(r[2])];
    return j == null ? null : HIST.rows[j];
  }
  function bars(years, series, marks, label, W) {
    W = W || 880; var H = 210, pad = 34, n = years.length, mx = 1;
    series.forEach(function (v) { if (v > mx) mx = v; }); (marks || []).forEach(function (v) { if (v > mx) mx = v; });
    var bw = (W - pad) / n;
    var s = '<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + esc(label) + '">';
    years.forEach(function (y, k) {
      var v = series[k], x = pad + k * bw;
      if (v == null) s += '<rect x="' + (x + 3) + '" y="' + (H - 40) + '" width="' + (bw - 6) + '" height="18" fill="none" stroke="currentColor" stroke-dasharray="2 3" opacity=".35"><title>FY' + y + ": not available</title></rect>";
      else { var h = (H - 40) * v / mx; s += '<rect x="' + (x + 3) + '" y="' + (H - 22 - h) + '" width="' + (bw - 6) + '" height="' + Math.max(h, 0.5) + '" fill="var(--bar)"><title>FY' + y + ": " + money(v) + "</title></rect>"; }
      var m = marks && marks[k];
      if (m != null) { var hm = (H - 40) * m / mx; s += '<rect x="' + (x + 1) + '" y="' + (H - 22 - hm - 2) + '" width="' + (bw - 2) + '" height="3" fill="var(--red)"><title>FY' + y + " proposed: " + money(m) + "</title></rect>"; }
      if (n <= 14 || k % 2 === 0) s += '<text x="' + (x + bw / 2) + '" y="' + (H - 6) + '" text-anchor="middle">' + String(y).slice(2) + "</text>";
    });
    s += '<text x="0" y="12">' + esc(money(mx, true)) + "</text></svg>";
    return '<div class="hist">' + s + "</div>";
  }
  function splitHtml(r) {
    var t = r[4] + r[5] + r[6] + r[7]; if (!t) return "";
    var parts = [[r[4], "k1", "Personnel (PS)", "ps"], [r[5], "k2", "Operations (MOOE)", "mooe"], [r[6], "k3", "Financial (FinEx)", "finex"], [r[7], "k4", "Capital (CO)", "co"]];
    return '<div class="splitbar">' + parts.map(function (p) { return p[0] ? '<i class="' + p[1] + '" style="width:' + (p[0] / t * 100).toFixed(2) + '%"></i>' : ""; }).join("") + "</div>" +
      '<div class="splitkey">' + parts.filter(function (p) { return p[0]; }).map(function (p) { return '<span><i class="' + p[1] + '"></i>' + p[2] + " " + money(p[0], true) + gq(p[3]) + "</span>"; }).join("") + "</div>";
  }
  function amendmentsFor(agIdx, year) {
    return (AM.rows || []).filter(function (a) { return a[0] === year && (agIdx == null || a[3] === agIdx); });
  }
  function amHtml(rows, showAgency) {
    if (!rows.length) return "";
    return rows.map(function (a) {
      var u = safeUrl(a[9]);
      return '<div class="amrow"><span class="tag sen">' + esc(a[1] || "Senate") + "</span><b>" + esc(a[2]) + "</b>" +
        (showAgency ? " · " + esc(a[3] != null ? agName(a[3]) + " (" + deptShort(a[3]) + ")" : a[4]) : "") +
        (a[5] ? " · " + esc(a[5]) : "") + (a[6] != null ? " · <b>" + money(a[6]) + "</b>" : "") + (a[7] ? " · " + esc(a[7]) : "") +
        (a[11] ? '<p class="ex">“' + esc(a[11]) + "”</p>" : "") +
        '<p class="ex">' + (a[12] ? "Checked against the source." : "Read by machine from the source; check it before citing.") +
        (u ? ' <a href="' + esc(u) + '" target="_blank" rel="noopener">' + esc(a[8] || "Source") + (a[10] ? ", p. " + esc(a[10]) : "") + "</a>" : "") + "</p></div>";
    }).join("");
  }
  function dbmLink(e) {
    var p = (e.provenance || []).filter(safeUrl)[0];
    return p ? '<a href="' + esc(p) + '" target="_blank" rel="noopener">' + esc(e.source) + "</a>" : esc(e.source);
  }
  function openLine(i) {
    var r = LINES[i], e = ED, c = e.kind === "gaa" ? lineChange(r) : "", h = historyFor(r);
    var html = '<h3 id="dlg-title">' + tagHtml(c) + esc(r[2]) + "</h3>" +
      '<p class="sub">' + esc(agName(r[0])) + " · " + esc(deptName(r[0])) + " · " + esc(CLS[AG.rows[r[0]][1]]) + "</p>";
    html += '<dl class="kv"><dt>' + esc(edLabel(e)) + "</dt><dd><b>" + money(r[3]) + "</b></dd>";
    if (r[10] != null) html += "<dt>" + esc(e.kind === "gaa" ? "President proposed (NEP " + e.year + ")" : "Enacted, FY" + (e.year - 1)) + "</dt><dd>" + money(r[10]) + (delta(r) ? ' <span class="delta ' + (delta(r) > 0 ? "up" : "dn") + '">' + signed(delta(r)) + (r[10] ? " (" + pct(r[3], r[10]).toFixed(1) + "%)" : "") + "</span>" : "") + "</dd>";
    if (r[1]) html += "<dt>PAP code " + gq("pap") + "</dt><dd>" + esc(r[1]) + "</dd>";
    if (r[9]) html += "<dt>Operating unit</dt><dd>" + esc(r[9] === "*" ? "Several" : r[9]) + "</dd>";
    if (reg(r)) html += "<dt>Region " + gq("region") + "</dt><dd>" + esc(REGIONS[reg(r)] || reg(r)) + "</dd>";
    html += "</dl>";
    if (c === "removed") html += '<p class="banner">The President proposed this item; the enacted law does not include it.</p>';
    if (c === "added" && r[12] == null) html += '<p class="banner">Not in the President’s proposal: Congress added this item ' + gq("added") + ".</p>";
    if (r[12] != null && GROUPS[r[12]]) {
      var g = GROUPS[r[12]];
      var gname = g[4] ? esc(g[2]) + (g[1] ? " (PAP " + esc(g[1]) + "…)" : "") : "Lines with PAP codes starting " + esc(g[1] || "—");
      html += '<div class="stmt"><p><b>Compared as part of a program</b> ' + gq("group") + "</p><p>" + gname + ": " +
        (e.kind === "gaa" ? "enacted " + money(g[3]) + " across " + g[5].toLocaleString() + " lines; the President proposed " + money(g[4]) : "proposed " + money(g[3]) + "; enacted the year before " + money(g[4])) +
        (g[4] ? " (" + signed(g[3] - g[4]) + ")." : (e.kind === "gaa" ? ". The President proposed nothing for this program: Congress added it." : ".")) + "</p></div>";
    }
    html += splitHtml(r);
    if (h) html += "<h4>This line since FY" + AG.years[0] + "</h4>" + bars(AG.years, h[3], null, "History of " + r[2]) + '<p class="note">Enacted amounts (GAA), traced by PAP code or by name within the agency. Dashed boxes: year not available or line not found that year.</p>';
    var A = AG.rows[r[0]];
    html += "<h4>" + esc(A[5]) + ", all lines</h4>" + bars(AG.years, A[6], A[7], "History of " + A[5]) + '<p class="note">Bars: enacted (GAA). Red ticks: proposed (NEP).</p>';
    var am = amendmentsFor(r[0], e.year);
    if (am.length) html += "<h4>Senate amendments recorded for this agency, FY" + e.year + "</h4>" + amHtml(am, false);
    html += '<p class="links">Source: ' + dbmLink(e) + '</p><p class="note">Checks: ' + esc(e.checks || "") + "</p>";
    showDialog(html);
  }
  function showDialog(html) {
    $("dlg-body").innerHTML = html; wireGloss($("dlg-body"));
    var d = $("dlg"); if (!d.open) d.showModal(); d.scrollTop = 0;
  }

  /* ------------------------------------------------------------------ departments */
  function renderDepts() {
    var y = ED.year, gi = yi(y), k = ED.kind === "gaa" ? 6 : 7, ok = ED.kind === "gaa" ? 7 : 6, oy = ED.kind === "gaa" ? gi : yi(y - 1);
    var D = {};
    AG.rows.forEach(function (a, i) {
      var v = a[k][gi] || 0, o = oy >= 0 ? (a[ok][oy] || 0) : 0; if (!v && !o) return;
      var key = a[1] === "D" ? a[3] : CLS[a[1]];
      var x = D[key] || (D[key] = { name: key, v: 0, o: 0, ag: [] }); x.v += v; x.o += o; x.ag.push(i);
    });
    var list = Object.keys(D).map(function (n) { return D[n]; }).sort(function (a, b) { return b.v - a.v; });
    var mx = list.length ? Math.max(list[0].v, list[0].o) : 1;
    var hasO = ED.compare != null;
    $("aglegend").innerHTML = "<span><i></i>" + esc(edLabel(ED)) + "</span>" + (hasO ? "<span><s></s>" + esc(ED.kind === "gaa" ? "President's proposal (NEP)" : "FY" + (y - 1) + " enacted") + "</span>" : "");
    $("depts").innerHTML = list.map(function (d, j) {
      return '<button class="ag" type="button" aria-expanded="false" data-j="' + j + '"><span class="nm">' + esc(d.name) + '</span><span class="bars"><i style="width:' + (d.v / mx * 100).toFixed(2) + '%"></i>' +
        (hasO ? '<s style="width:' + (d.o / mx * 100).toFixed(2) + '%"></s>' : "") + '</span><span class="v">' + money(d.v, true) + "</span></button>";
    }).join("");
    Array.prototype.forEach.call($("depts").querySelectorAll(".ag"), function (b) {
      b.onclick = function () {
        var open = b.getAttribute("aria-expanded") === "true";
        Array.prototype.forEach.call($("depts").querySelectorAll(".ag"), function (x) { x.setAttribute("aria-expanded", "false"); });
        if (open) { $("drill").innerHTML = ""; return; }
        b.setAttribute("aria-expanded", "true"); drill(list[+b.dataset.j]);
      };
    });
  }
  function drill(d) {
    var y = ED.year, k = ED.kind === "gaa" ? 6 : 7, gi = yi(y);
    var ags = d.ag.slice().sort(function (a, b) { return (AG.rows[b][k][gi] || 0) - (AG.rows[a][k][gi] || 0); });
    var tot = AG.years.map(function (yy, j) { var s = null; d.ag.forEach(function (i) { var v = AG.rows[i][6][j]; if (v != null) s = (s || 0) + v; }); return s; });
    var nep = AG.years.map(function (yy, j) { var s = null; d.ag.forEach(function (i) { var v = AG.rows[i][7][j]; if (v != null) s = (s || 0) + v; }); return s; });
    var html = '<div class="drill"><h3>' + esc(d.name) + "</h3>" + bars(AG.years, tot, nep, d.name) + '<p class="note">Bars: enacted (GAA). Red ticks: proposed (NEP).</p>' +
      '<div class="scroll"><table><thead><tr><th class="l">Agency</th><th>' + esc(ED.kind === "gaa" ? "Enacted FY" + y : "Proposed FY" + y) + "</th>" + (ED.compare ? "<th>" + esc(cmpLabel(ED)) + "</th><th>Change</th>" : "") + "</tr></thead><tbody>";
    ags.forEach(function (i) {
      var a = AG.rows[i], v = a[k][gi] || 0, o = ED.kind === "gaa" ? a[7][gi] : a[6][yi(y - 1)];
      html += '<tr><td class="l"><button type="button" class="btnlink" data-ag="' + i + '">' + esc(a[5]) + "</button></td><td>" + money(v, true) + "</td>" +
        (ED.compare ? "<td>" + money(o, true) + "</td><td>" + (o != null ? signed(v - o) : "—") + "</td>" : "") + "</tr>";
    });
    html += "</tbody></table></div>";
    var am = (AM.rows || []).filter(function (a) { return a[0] === y && a[3] != null && d.ag.indexOf(a[3]) >= 0; });
    if (am.length) html += "<h4>Senate amendments recorded, FY" + y + "</h4>" + amHtml(am, true);
    html += '<p class="links"><button type="button" class="btnlink" id="drill-search">Show this department’s lines</button></p></div>';
    $("drill").innerHTML = html; wireGloss($("drill"));
    Array.prototype.forEach.call($("drill").querySelectorAll("[data-ag]"), function (b) { b.onclick = function () { openAgency(+b.dataset.ag); }; });
    $("drill-search").onclick = function () {
      var a = AG.rows[d.ag[0]]; state.dept = a[1] === "D" ? a[3] : ""; state.cls = a[1] === "D" ? "" : a[1]; state.q = ""; state.n = 50;
      renderFacets(); search(); writeHash(); $("results").scrollIntoView();
    };
  }
  function openAgency(i) {
    var a = AG.rows[i], rows = [];
    LINES.forEach(function (r, j) { if (r[0] === i) rows.push(j); });
    rows.sort(function (x, y) { return Math.max(LINES[y][3], LINES[y][10] || 0) - Math.max(LINES[x][3], LINES[x][10] || 0); });
    var html = '<h3 id="dlg-title">' + esc(a[5]) + '</h3><p class="sub">' + esc(a[3]) + " · " + esc(CLS[a[1]]) + "</p>" + bars(AG.years, a[6], a[7], a[5]) +
      '<p class="note">Bars: enacted (GAA). Red ticks: proposed (NEP). Dashed: year not available.</p><div class="scroll"><table><thead><tr><th class="l">FY</th><th>Proposed (NEP)</th><th>Enacted (GAA)</th><th>Congress</th></tr></thead><tbody>' +
      AG.years.map(function (y, j) { var g = a[6][j], n = a[7][j]; if (g == null && n == null) return ""; return "<tr><td class=\"l\">" + y + "</td><td>" + money(n, true) + "</td><td>" + money(g, true) + "</td><td>" + (g != null && n != null ? signed(g - n) : "—") + "</td></tr>"; }).reverse().join("") +
      "</tbody></table></div><h4>Largest lines, " + esc(edLabel(ED)) + "</h4>" +
      rows.slice(0, 25).map(function (j) { return rowHtml(j, LINES[rows[0]] ? Math.max(LINES[rows[0]][3], LINES[rows[0]][10] || 0) : 1); }).join("");
    var am = amendmentsFor(i, ED.year);
    if (am.length) html += "<h4>Senate amendments recorded, FY" + ED.year + "</h4>" + amHtml(am, false);
    showDialog(html);
    Array.prototype.forEach.call($("dlg-body").querySelectorAll(".row.click"), function (el) { el.onclick = function () { openLine(+el.dataset.i); }; });
  }

  /* ------------------------------------------------------------------ Congress */
  function renderCongress() {
    var c = ED.kind === "gaa" ? META.congress[String(ED.year)] : null;
    $("congress-band").hidden = !c;
    if (!c) return;
    $("csub").innerHTML = "FY" + ED.year + ": the President's proposal (NEP) compared with the budget law Congress passed (GAA), line by line or, where the proposal listed only lump sums, program by program " + gq("group") + ". Congress acts as a whole; this shows what changed, not who changed it.";
    $("cfigs").innerHTML = [["Proposed (NEP)", money(c.nep_total, true)], ["Enacted (GAA)", money(c.gaa_total, true)], ["Added items", money(c.added, true) + "", true], ["Increases", money(c.up, true)], ["Cuts", money(c.down, true)], ["Removed items", money(c.removed, true)]]
      .map(function (f) { return '<div class="fig' + (f[2] ? " red" : "") + '"><b>' + esc(f[1]) + "</b><span>" + esc(f[0]) + "</span></div>"; }).join("");
    var mx = 1; c.agencies.slice(0, 15).forEach(function (x) { mx = Math.max(mx, Math.abs(x[1] - x[2])); });
    $("cag").innerHTML = c.agencies.slice(0, 15).map(function (x) {
      var d = x[1] - x[2];
      return '<div class="row click" data-ag="' + x[0] + '" tabindex="0" role="button"><div><div class="n">' + esc(agName(x[0])) + '</div><div class="m">' + esc(deptShort(x[0])) + " · proposed " + money(x[2], true) + " → enacted " + money(x[1], true) + '</div></div><div class="v"><span class="delta ' + (d > 0 ? "up" : "dn") + '">' + signed(d) + '</span></div><div class="track"><i style="width:' + (Math.abs(d) / mx * 100).toFixed(1) + '%;' + (d < 0 ? "background:var(--hatch)" : "") + '"></i></div></div>';
    }).join("");
    Array.prototype.forEach.call($("cag").querySelectorAll("[data-ag]"), function (b) { b.onclick = function () { openAgency(+b.dataset.ag); }; });
    /* additions: groups with no NEP money and line-level added lines; cuts: removed lines, groups/lines cut */
    var adds = [], cuts = [];
    GROUPS.forEach(function (g, j) { if (g[4] === 0 && g[3] > 0) adds.push({ g: j, v: g[3] }); else if (g[3] < g[4]) cuts.push({ g: j, v: g[4] - g[3] }); });
    LINES.forEach(function (r, j) {
      if (r[12] != null) return;
      if (r[11] === "added") adds.push({ i: j, v: r[3] });
      else if (r[11] === "removed" || r[11] === "down") cuts.push({ i: j, v: (r[10] || 0) - r[3] });
    });
    adds.sort(function (a, b) { return b.v - a.v; }); cuts.sort(function (a, b) { return b.v - a.v; });
    var item = function (x, sign) {
      if (x.i != null) { var r = LINES[x.i]; return '<div class="row click" data-i="' + x.i + '" tabindex="0" role="button"><div><div class="n">' + tagHtml(r[11]) + esc(r[2]) + '</div><div class="m">' + esc(agName(r[0])) + " · " + esc(deptShort(r[0])) + '</div></div><div class="v">' + sign + money(x.v, true) + "</div></div>"; }
      var g = GROUPS[x.g]; return '<div class="row"><div><div class="n">' + (g[3] === 0 ? tagHtml("removed") : "") + (g[4] ? esc(g[2]) : "New projects, PAP " + esc(g[1] || "") + "… (largest: " + esc(g[2]) + ")") + (g[5] ? ' <span class="pill">' + g[5].toLocaleString() + ' lines</span>' : "") + '</div><div class="m">' + esc(agName(g[0])) + " · " + esc(deptShort(g[0])) + " · program, compared as a group" + '</div></div><div class="v">' + sign + money(x.v, true) + "</div></div>";
    };
    $("cadd").innerHTML = adds.slice(0, 12).map(function (x) { return item(x, "+"); }).join("") || '<p class="empty">None.</p>';
    $("ccut").innerHTML = cuts.slice(0, 12).map(function (x) { return item(x, "−"); }).join("") || '<p class="empty">None.</p>';
    Array.prototype.forEach.call(document.querySelectorAll("#cadd .row.click, #ccut .row.click"), function (el) { el.onclick = function () { openLine(+el.dataset.i); }; });
    var am = amendmentsFor(null, ED.year);
    var s = META.amendments && META.amendments[String(ED.year)];
    var who = '<p class="sub">Only an official record can say who proposed a change. The Senate publishes its senators’ amendments; the House of Representatives does not publish its members’ individual amendments, so House changes appear here only as changes, without names.</p>';
    if (am.length) {
      who += '<p class="note">' + am.length + " amendments by " + s.proponents + " legislators recorded for FY" + ED.year + (s.reviewed < am.length ? ", " + (am.length - s.reviewed) + " of them read by machine and not yet checked" : "") + ".</p>";
      var byP = {}; am.forEach(function (a) { var p = byP[a[2]] || (byP[a[2]] = { n: 0, v: 0 }); p.n++; p.v += a[6] || 0; });
      who += '<div class="scroll"><table><thead><tr><th class="l">Proposed by</th><th>Amendments</th><th>Amount named</th></tr></thead><tbody>' +
        Object.keys(byP).sort(function (a, b) { return byP[b].v - byP[a].v; }).map(function (p) { return '<tr><td class="l">' + esc(p) + "</td><td>" + byP[p].n + "</td><td>" + money(byP[p].v, true) + "</td></tr>"; }).join("") + "</tbody></table></div>";
      who += "<details><summary>All " + am.length + " amendments with their sources</summary>" + amHtml(am, true) + "</details>";
    } else {
      who += '<p class="note">No legislator-attributed amendments are loaded for FY' + ED.year + " yet. When the Senate’s records for this year are read, each amendment will be listed here with the senator’s name, the agency, the amount and a link to the page it came from.</p>";
    }
    $("who").innerHTML = who; wireGloss($("congress-band"));
  }


  /* ------------------------------------------------------------------ the budget bill now in Congress (Senate General Summary) */
  function renderBill() {
    if (!BILL) return;
    var B = BILL, T = B.totals, C = {}; B.cols.forEach(function (c, i) { C[c] = i; });
    $("bill-band").hidden = false;
    var pending = B.stages.filter(function (s) { return s.status !== "done"; }).length;
    $("bh").textContent = "FY" + B.year + " budget: " + (pending ? "the bill in Congress" : "passed");
    $("bsub").innerHTML = "The President proposed it, the House passed it as H.B. No. 10858, and the Senate amended it. This compares the three versions, agency by agency, for new programmed appropriations " + gq("programmed") + " (the part Congress votes on line by line; automatic appropriations such as debt interest and the LGU tax share are set by law). The final version agreed by both chambers will be added when it is published.";
    $("bsteps").innerHTML = B.stages.map(function (s) { return '<li class="' + (s.status === "done" ? "done" : "todo") + '">' + esc(s.step) + (s.date ? " <span class=\"m\">" + esc(new Date(s.date + "T12:00:00").toLocaleDateString("en", { day: "numeric", month: "short", year: "numeric" })) + "</span>" : "") + (s.status === "done" ? "" : " <span class=\"m\">(pending)</span>") + "</li>"; }).join("");
    var mv = function (a, b) { return b === a ? "same total as" : signed(b - a); };
    $("bfigs").innerHTML = [["Proposed (NEP)", money(T.nep, true)], ["House version", money(T.house, true), mv(T.nep, T.house) + " vs proposed"], ["Senate version", money(T.senate, true), mv(T.house, T.senate) + (T.house === T.senate ? " the House" : " vs House")],
      ["Moved by the Senate", money(T.moved, true), "cut from some items, added to others", true], ["Unprogrammed, Senate version", money(T.unprogrammed_senate, true), mv(T.unprogrammed_house, T.unprogrammed_senate) + " vs House"]]
      .map(function (f) { return '<div class="fig' + (f[3] ? " red" : "") + '"><b>' + esc(f[1]) + "</b><span>" + esc(f[0]) + (f[2] ? "<br>" + esc(f[2]) : "") + "</span></div>"; }).join("");
    var tc = function (x) { return x.toLowerCase().replace(/\b\w+/g, function (w, i) { return i && /^(of|and|the|in|to|for|on)$/.test(w) ? w : w.charAt(0).toUpperCase() + w.slice(1); }).replace(/\b(Afp|Lgus?|Barmm|Suc)\b/g, function (w) { return w.toUpperCase(); }); };
    var osec = function (r) { return /^office of the secretary/i.test(r[C.agency] || ""); };
    var label = function (r) { return !r[C.agency] || osec(r) ? tc(r[C.department]) : r[C.agency]; };
    var sub = function (r) { return !r[C.agency] ? "Special purpose fund" : osec(r) ? "Office of the Secretary" : tc(r[C.department]) + (r[C.group] ? " · " + tc(r[C.group]) : ""); };
    var list = function (rows, val, from, to, fromL, toL) {
      var mx = 1; rows.forEach(function (r) { mx = Math.max(mx, Math.abs(val(r))); });
      return rows.map(function (r) {
        var d = val(r), ai = r[C.agency_index];
        return '<div class="row' + (ai != null ? ' click" data-ag="' + ai + '" tabindex="0" role="button"' : '"') + '><div><div class="n">' + esc(label(r)) + '</div><div class="m">' + esc(sub(r)) + " · " + fromL + " " + money(r[from], true) + " → " + toL + " " + money(r[to], true) + '</div></div><div class="v"><span class="delta ' + (d > 0 ? "up" : "dn") + '">' + signed(d) + '</span></div><div class="track"><i style="width:' + (Math.abs(d) / mx * 100).toFixed(1) + "%;" + (d < 0 ? "background:var(--hatch)" : "") + '"></i></div></div>';
      }).join("") || '<p class="empty">None.</p>';
    };
    var sen = B.rows.filter(function (r) { return r[C.net]; }).sort(function (a, b) { return Math.abs(b[C.net]) - Math.abs(a[C.net]); }).slice(0, 15);
    var hou = B.rows.filter(function (r) { return r[C.nep] != null && r[C.house] !== r[C.nep]; }).sort(function (a, b) { return Math.abs(b[C.house] - b[C.nep]) - Math.abs(a[C.house] - a[C.nep]); }).slice(0, 15);
    $("bsen").innerHTML = list(sen, function (r) { return r[C.net]; }, C.house, C.senate, "House", "Senate");
    $("bhou").innerHTML = list(hou, function (r) { return r[C.house] - r[C.nep]; }, C.nep, C.house, "proposed", "House");
    var cell = function (v) { return v == null ? "—" : money(v, true); };
    var last = "", body = B.rows.map(function (r) {
      var h = r[C.department] !== last ? '<tr class="grp"><td class="l" colspan="5"><b>' + esc(r[C.dept_num] || "") + ". " + esc(tc(r[C.department])) + "</b></td></tr>" : "";
      last = r[C.department];
      return h + '<tr><td class="l">' + esc(r[C.agency] || "(one item)") + "</td><td>" + cell(r[C.nep]) + "</td><td>" + cell(r[C.house]) + "</td><td>" + (r[C.net] ? signed(r[C.net]) : "—") + "</td><td>" + cell(r[C.senate]) + "</td></tr>";
    }).join("");
    $("btab").innerHTML = '<thead><tr><th class="l">Department / agency</th><th>Proposed (NEP)</th><th>House (H.B. 10858)</th><th>Senate change</th><th>Senate version</th></tr></thead><tbody>' + body + "</tbody>";
    $("bsrc").innerHTML = "Source: Senate Committee on Finance, <a href=\"" + esc(B.source_url) + "\" target=\"_blank\" rel=\"noopener\">General Summary of H.B. No. 10858 as approved on third reading</a> (thousand pesos, shown as pesos); proposed amounts from DBM’s NEP " + B.year + ". The Senate’s published amendment tables list the changes but do not name the senator behind each one, so none are named here. Totals add up line by line and to the Senate’s own totals; the build stops if they do not.";
    Array.prototype.forEach.call($("bill-band").querySelectorAll("[data-ag]"), function (b) { b.onclick = function () { openAgency(+b.dataset.ag); }; });
    wireGloss($("bill-band"));
  }

  /* ------------------------------------------------------------------ debt, deficits and interest (Bureau of the Treasury) */
  function lines(xs, list, label, W, fmt) {
    W = W || 1150; var H = 230, L = 40, R = 10, T = 12, B = 26, mx = 0, mn = 0;
    list.forEach(function (s) { s.v.forEach(function (v) { if (v != null) { if (v > mx) mx = v; if (v < mn) mn = v; } }); });
    mx = Math.ceil(mx); var sx = function (i) { return L + (W - L - R) * (xs.length > 1 ? i / (xs.length - 1) : 0); }, sy = function (v) { return T + (H - T - B) * (1 - (v - mn) / ((mx - mn) || 1)); };
    var s = '<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + esc(label) + '">';
    for (var g = 0; g <= 4; g++) { var gv = mn + (mx - mn) * g / 4, y = sy(gv); s += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y + '" y2="' + y + '" stroke="currentColor" opacity=".12"/><text x="2" y="' + (y + 4) + '">' + esc(fmt ? fmt(gv) : gv.toFixed(1)) + "</text>"; }
    var step = Math.max(1, Math.ceil(xs.length / 14));
    xs.forEach(function (x, i) { if (i % step === 0 || i === xs.length - 1) s += '<text x="' + sx(i) + '" y="' + (H - 6) + '" text-anchor="middle">' + esc(String(x)) + "</text>"; });
    list.forEach(function (sr) {
      var d = "", pen = false;
      sr.v.forEach(function (v, i) { if (v == null) { pen = false; return; } d += (pen ? "L" : "M") + sx(i).toFixed(1) + " " + sy(v).toFixed(1) + " "; pen = true; });
      s += '<path d="' + d + '" fill="none" stroke="' + sr.c + '" stroke-width="2.2"' + (sr.dash ? ' stroke-dasharray="5 4"' : "") + "><title>" + esc(sr.n) + "</title></path>";
      sr.v.forEach(function (v, i) { if (v != null) s += '<circle cx="' + sx(i).toFixed(1) + '" cy="' + sy(v).toFixed(1) + '" r="2.6" fill="' + sr.c + '"><title>' + esc(sr.n + ", " + xs[i] + ": " + (fmt ? fmt(v) : v)) + "</title></circle>"; });
    });
    s += "</svg>";
    return '<div class="hist">' + s + '</div><div class="splitkey">' + list.map(function (sr) { return '<span><i style="background:' + sr.c + (sr.dash ? ";opacity:.6" : "") + '"></i>' + esc(sr.n) + "</span>"; }).join("") + "</div>";
  }
  function renderDebt() {
    if (!FIS) return;
    $("debt-band").hidden = false;
    var Y = FIS.years, R = FIS.rows, k = function (m) { return m == null ? null : m * 1000; }, n = Y.length - 1;
    var pc = function (v) { return v == null ? "—" : v.toFixed(2) + "%"; };
    var Ld = FIS.latest_debt, Yt = FIS.ytd, Mr = FIS.monthly_rates, mi = Mr.months.length - 1;
    $("dsub").innerHTML = "Figures from the Bureau of the Treasury, which does the government’s borrowing. Interest is a cost the budget must cover before anything else " + gq("interest") + ".";
    var figs = [];
    if (Ld) figs.push(["Debt, end " + Ld.month + " " + Ld.year, money(k(Ld.total), true), "debt"]);
    if (Yt) { figs.push(["Interest paid, Jan–" + Yt.through + " " + Yt.year, money(k(Yt.interest), true), "interest", true]); figs.push(["Deficit, Jan–" + Yt.through + " " + Yt.year, money(k(-Yt.deficit), true), "deficit"]); }
    figs.push(["Interest paid, " + Y[n], money(k(R.interest[n]), true), "interest"]);
    figs.push(["Average rate on the debt, " + Y[n], pc(R.avg_rate[n]), "avgrate", true]);
    if (mi >= 0) { var mlab = new Date(Mr.months[mi] + "-15").toLocaleString("en", { month: "short", year: "numeric" }); figs.push(["91-day T-bill, " + mlab, pc(Mr.t91[mi]), "tbill"]); if (Mr.b10[mi] != null) figs.push(["10-year bond, " + mlab, pc(Mr.b10[mi]), "tbill"]); }
    $("dfigs").innerHTML = figs.map(function (f) { return '<div class="fig' + (f[3] ? " red" : "") + '"><b>' + esc(f[1]) + "</b><span>" + esc(f[0]) + gq(f[2]) + "</span></div>"; }).join("");
    var Yx = Y.slice(), ints = R.interest.map(k), bud = R.interest_budgeted.map(k), defs = R.deficit.map(function (v) { return v == null ? null : -v * 1000; });
    if (Yt) { Yx = Yx.concat([Yt.year]); ints = ints.concat([k(Yt.interest)]); defs = defs.concat([k(-Yt.deficit)]); var b = FIS.budget_interest[String(Yt.year)]; bud = bud.concat([b && b.gaa != null ? k(b.gaa) : null]); }
    $("dint").innerHTML = bars(Yx, ints, bud, "Interest paid by year", 560) + (Yt ? '<p class="note">' + Yt.year + ": January–" + esc(Yt.through) + " only.</p>" : "");
    $("ddef").innerHTML = bars(Yx, defs, null, "Deficit by year", 560) + (Yt ? '<p class="note">' + Yt.year + ": January–" + esc(Yt.through) + " only.</p>" : "");
    $("drates").innerHTML = lines(Y, [{ n: "Average rate on all debt (calculated)", v: R.avg_rate, c: "var(--bar)" }, { n: "91-day Treasury bill (new borrowing)", v: R.t91, c: "var(--red)" }, { n: "10-year Treasury bond (new borrowing)", v: R.b10, c: "var(--link)", dash: true }], "Interest rates by year", 1150, function (v) { return v.toFixed(1) + "%"; }) +
      '<p class="note">Yearly averages. The average rate on all debt moves slowly because most of the debt was borrowed years ago ' + gq("avgrate") + ". Auction rates show what new borrowing costs " + gq("tbill") + ". A gap in a line means no auction of that bond that year.</p>";
    var rows = Y.map(function (y, i) {
      var g = R.gdp[i], ipr = R.revenue[i] ? R.interest[i] / R.revenue[i] * 100 : null;
      return "<tr><td class=\"l\">" + y + "</td><td>" + money(k(R.revenue[i]), true) + "</td><td>" + money(k(R.expenditure[i]), true) + "</td><td>" + money(k(-R.deficit[i]), true) + "</td><td>" + (g ? pc(-R.deficit[i] / g * 100) : "—") +
        "</td><td>" + money(k(R.interest[i]), true) + "</td><td>" + money(k(R.interest_budgeted[i]), true) + "</td><td>" + pc(ipr) + "</td><td>" + money(k(R.debt[i]), true) + "</td><td>" + (g ? pc(R.debt[i] / g * 100) : "—") + "</td><td>" + pc(R.avg_rate[i]) + "</td><td>" + pc(R.t91[i]) + "</td><td>" + pc(R.b10[i]) + "</td></tr>";
    }).reverse();
    if (Yt) rows.unshift('<tr><td class="l">' + Yt.year + " (Jan–" + esc(Yt.through) + ")</td><td>" + money(k(Yt.revenue), true) + "</td><td>" + money(k(Yt.expenditure), true) + "</td><td>" + money(k(-Yt.deficit), true) + "</td><td>—</td><td>" + money(k(Yt.interest), true) + "</td><td>" +
      (FIS.budget_interest[String(Yt.year)] ? money(k(FIS.budget_interest[String(Yt.year)].gaa), true) + " (full year)" : "—") + "</td><td>" + pc(Yt.interest / Yt.revenue * 100) + "</td><td>" + (Ld ? money(k(Ld.total), true) + " (" + esc(Ld.month) + ")" : "—") + "</td><td>—</td><td>—</td><td>—</td><td>—</td></tr>");
    $("dtab").innerHTML = '<thead><tr><th class="l">Year</th><th>Revenue</th><th>Spending</th><th>Deficit</th><th>Deficit % GDP</th><th>Interest paid</th><th>Interest budgeted (GAA)</th><th>Interest % revenue</th><th>Debt, year end</th><th>Debt % GDP</th><th>Average rate on debt</th><th>91-day T-bill</th><th>10-year bond</th></tr></thead><tbody>' + rows.join("") + "</tbody>";
    var nx = FIS.budget_interest[String((Yt ? Yt.year : Y[n]) + 1)];
    $("dsrc").innerHTML = (nx && nx.nep ? "The President’s proposal for " + ((Yt ? Yt.year : Y[n]) + 1) + " sets aside " + money(k(nx.nep)) + " for interest. " : "") +
      "Sources: Bureau of the Treasury, <a href=\"https://www.treasury.gov.ph/?page_id=4221\" target=\"_blank\" rel=\"noopener\">cash operations</a>, <a href=\"https://www.treasury.gov.ph/?page_id=12407\" target=\"_blank\" rel=\"noopener\">National Government debt</a> and <a href=\"https://www.treasury.gov.ph/?page_id=12658\" target=\"_blank\" rel=\"noopener\">government securities rates</a>; budgeted interest from the General Appropriations Act. Data built " + esc(FIS.built) + ". The average rate on the debt is calculated here " + gq("avgrate") + ".";
  }

  /* ------------------------------------------------------------------ twelve-year history */
  function renderHistory() {
    var years = AG.years, g = years.map(function (y) { var e = edition("GAA" + y); return e ? e.total : null; }), n = years.map(function (y) { var e = edition("NEP" + y); return e ? e.total : null; });
    $("hist").outerHTML = bars(years, g, n, "National budget by year", 1150).replace('class="hist"', 'class="hist" id="hist"');
    var miss = (META.not_published || []).filter(function (x) { return x.kind === "gaa" && years.indexOf(x.year) >= 0; });
    $("hsub").innerHTML = "Enacted budget (bars) and the President's proposal (red ticks), FY" + years[0] + "–" + years[years.length - 1] + ". Select a year in the list at the top to see its lines." +
      (META.editions.filter(function (e) { return e.note; }).map(function (e) { return " † FY" + e.year + ": " + esc(e.note); }).join("")) +
      (META.editions.some(function (e) { return e.scope === "new"; }) ? " * New appropriations only: DBM’s spreadsheet for that year leaves out automatic appropriations." : "") +
      (miss.length ? " Not yet available line by line: " + miss.map(function (x) { return "FY" + x.year + " (" + esc(x.why) + ")"; }).join("; ") + "." : "");
    $("htab").innerHTML = '<thead><tr><th class="l">FY</th><th>Proposed (NEP)</th><th>Enacted (GAA)</th><th>Congress</th><th>Lines</th></tr></thead><tbody>' +
      years.slice().reverse().map(function (y) {
        var G = edition("GAA" + y), N = edition("NEP" + y);
        return '<tr><td class="l">' + y + "</td><td>" + (N ? money(N.total, true) : "—") + "</td><td>" + (G ? money(G.total, true) + (G.scope === "new" ? " *" : "") + (G.note ? " †" : "") : "—") + "</td><td>" + (G && N ? signed(G.total - N.total) : "—") + "</td><td>" + (G ? G.lines.toLocaleString() : "—") + "</td></tr>";
      }).join("") + "</tbody>";
  }
  function renderAbout() {
    var rows = META.editions.slice().sort(function (a, b) { return a.year - b.year; }).map(function (e) { return "<li><b>" + esc(edLabel(e)) + "</b>: " + dbmLink(e) + ". " + esc(e.checks) + "</li>"; }).join("");
    var miss = (META.not_published || []).map(function (x) { return "<li>" + esc(x.kind.toUpperCase() + " " + x.year) + ": " + esc(x.why) + "</li>"; }).join("");
    $("about-body").innerHTML = "<p>Every amount is in the Department of Budget and Management’s own files, in thousand pesos, shown here as pesos. A year is published only if its lines add up to the file’s grand total and to the headline total of the law; the full log is in the <a href=\"results/REPORT.md\">build report</a>.</p><ul>" + rows + "</ul>" +
      (miss ? "<p>Not published:</p><ul>" + miss + "</ul>" : "") +
      "<p><b>Limits.</b> Amounts are appropriations (what may be committed), not what was actually spent. Unprogrammed appropriations are not included. Congress’s changes are measured against the President’s NEP spreadsheet; where DBM changed a line’s code between the two documents, a line can show as removed and added. Proposers are named only from official records, mainly the Senate’s; the House does not publish its members’ amendments. See the <a href=\"https://github.com/YobieBenjamin/philippine-budget-explorer#known-problems-limitations-and-risks\">known problems</a>.</p>";
  }

  /* ------------------------------------------------------------------ glossary */
  function openGloss(id) {
    var html = '<h3 id="dlg-title">Glossary</h3>' + GLOSS.map(function (g) { return '<div id="g-' + g[0] + '" class="stmt' + (g[0] === id ? " quote" : "") + '"><p><b>' + esc(g[1]) + "</b></p><p>" + esc(g[2]) + "</p></div>"; }).join("");
    showDialog(html);
    var el = $("g-" + id); if (el) el.scrollIntoView({ block: "center" });
  }
  function wireGloss() { /* glossary links are handled by one delegated listener (below) */ }
  document.addEventListener("click", function (ev) {
    var a = ev.target.closest && ev.target.closest("a.gq");
    if (a) { ev.preventDefault(); ev.stopPropagation(); openGloss(a.dataset.g); }
  }, true);

  /* ------------------------------------------------------------------ wiring */
  $("form").onsubmit = function (ev) { ev.preventDefault(); state.q = $("q").value.trim().slice(0, 200); state.n = 50; search(); writeHash(); };
  $("sort").onchange = function () { state.sort = $("sort").value; search(); writeHash(); };
  $("dlg-x").onclick = function () { $("dlg").close(); };
  $("dlg").addEventListener("click", function (ev) { if (ev.target === $("dlg")) $("dlg").close(); });
  $("glink").onclick = function (ev) { ev.preventDefault(); openGloss("howto"); };
  $("copy").onclick = function () { writeHash(); if (navigator.clipboard) navigator.clipboard.writeText(location.href); $("copy").textContent = "Link copied"; setTimeout(function () { $("copy").textContent = "Copy link"; }, 1500); };
  $("export").onclick = function () {
    var q = function (s) { s = String(s == null ? "" : s); if (/^[=+\-@\t\r]/.test(s)) s = "'" + s; return '"' + s.replace(/"/g, '""') + '"'; };
    var lines = [["edition", "department", "agency", "pap_code", "description", "amount_php", "compare_php", "change", "ps_php", "mooe_php", "finex_php", "co_php", "region", "operating_unit"].join(",")];
    lastList.forEach(function (x) { var r = LINES[x[0]]; lines.push([ED.id, deptName(r[0]), agName(r[0]), r[1], r[2], r[3] * 1000, r[10] == null ? "" : r[10] * 1000, lineChange(r), r[4] * 1000, r[5] * 1000, r[6] * 1000, r[7] * 1000, REGIONS[r[8]] || "", r[9]].map(q).join(",")); });
    var a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv" })); a.download = "philippine-budget-" + ED.id + ".csv"; a.click();
  };
  window.addEventListener("hashchange", function () { if (/^#glossary/.test(location.hash)) openGloss(location.hash.split("/")[1] || "howto"); });
  wireGloss(document);
  if (/^#glossary/.test(location.hash)) setTimeout(function () { openGloss(location.hash.split("/")[1] || "howto"); }, 0);
  boot();
})();
