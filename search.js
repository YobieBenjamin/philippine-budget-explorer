/* Search engine for the Philippine Budget Explorer. No dependencies; runs in the browser and in Node (tests).
   Matching is on whole words in a line's description, agency, department, operating unit, region and code.
   Ranking: 3 = the query is the line's code or exactly its name; 2 = the words appear together in the name;
   1 = every word appears somewhere. Within a level, larger amounts first (log scale). */
(function (root) {
  "use strict";
  var STOP = new Set("the of and for in on at to a an ng sa mga at with by from fy".split(" "));
  var SYN = {
    "4ps": ["pantawid pamilyang pilipino program", "pantawid"],
    "pantawid": ["pantawid pamilyang pilipino program"],
    "cct": ["pantawid pamilyang pilipino program"],
    "akap": ["ayuda para sa kapos ang kita", "ayuda sa kapos ang kita program"],
    "ayuda": ["ayuda para sa kapos ang kita", "assistance to individuals in crisis situation"],
    "aics": ["assistance to individuals in crisis situation"],
    "tupad": ["tulong panghanapbuhay sa ating disadvantaged displaced workers"],
    "maifip": ["medical assistance to indigent and financially incapacitated patients"],
    "philhealth": ["philippine health insurance corporation", "national health insurance program"],
    "flood": ["flood control", "flood mitigation", "drainage"],
    "flood control": ["flood mitigation", "flood control structure", "drainage"],
    "dpwh": ["department of public works and highways"],
    "deped": ["department of education"],
    "doh": ["department of health"],
    "dswd": ["department of social welfare and development"],
    "dnd": ["department of national defense"],
    "afp": ["armed forces of the philippines", "afp modernization"],
    "pnp": ["philippine national police"],
    "dilg": ["department of the interior and local government"],
    "da": ["department of agriculture"],
    "dotr": ["department of transportation"],
    "dict": ["department of information and communications technology"],
    "ched": ["commission on higher education"],
    "tesda": ["technical education and skills development authority"],
    "suc": ["state universities and colleges"],
    "sucs": ["state universities and colleges"],
    "nta": ["national tax allotment"],
    "ira": ["national tax allotment", "internal revenue allotment"],
    "barmm": ["bangsamoro autonomous region in muslim mindanao", "bangsamoro"],
    "nia": ["national irrigation administration"],
    "nfa": ["national food authority"],
    "pcg": ["philippine coast guard"],
    "ovp": ["office of the vice president", "office of the vice-president"],
    "op": ["office of the president"],
    "confidential": ["confidential expenses", "confidential and intelligence"],
    "intelligence": ["intelligence expenses", "confidential and intelligence"],
    "cif": ["confidential expenses", "intelligence expenses"],
    "classroom": ["classrooms", "school building", "basic educational facilities"],
    "school building": ["basic educational facilities", "classrooms"],
    "farm to market": ["farm-to-market road", "farm to market roads"],
    "fmr": ["farm-to-market road", "farm to market roads"],
    "free college": ["free higher education", "universal access to quality tertiary education"],
    "unprogrammed": ["unprogrammed appropriations"],
    "debt": ["debt interest payments", "interest payments"],
    "pension": ["pension and gratuity fund"],
    "calamity": ["national disaster risk reduction and management fund", "calamity fund"],
    "ndrrmf": ["national disaster risk reduction and management fund"],
    "mpbf": ["miscellaneous personnel benefits fund"],
    "sipag": ["sustainable infrastructure projects alleviating gaps"],
    "bip": ["basic infrastructure program"],
    "lgsf": ["local government support fund"],
    "ncr": ["national capital region", "metro manila"],
    "metro manila": ["national capital region"],
    "car": ["cordillera administrative region"],
    "mimaropa": ["region ivb", "mimaropa"],
    "calabarzon": ["region iva", "calabarzon"]
  };
  function stem(w) {
    if (w.length > 4 && /ies$/.test(w)) return w.slice(0, -3) + "y";
    if (w.length > 3 && /[^s]s$/.test(w)) return w.slice(0, -1);
    return w;
  }
  function norm(s) { return String(s || "").toLowerCase().replace(/[‐-―]/g, "-").replace(/[^a-z0-9ñ\- ]+/g, " ").replace(/-/g, " ").replace(/\s+/g, " ").trim(); }
  function words(s) {
    return norm(s).split(" ").filter(function (w) { return w && !STOP.has(w) && !/^(19|20)\d\d$/.test(w); }).map(stem);
  }
  function digits(s) { return String(s || "").replace(/\D/g, ""); }

  /* phrases: array of word arrays. Each phrase is an alternative way to say the query. */
  function parse(q) {
    var n = norm(q);
    var base = words(q);
    var phrases = base.length ? [base] : [];
    var key = n.replace(/\s+/g, " ");
    var alts = SYN[key] || (base.length === 1 ? SYN[base[0]] : null) || [];
    alts.forEach(function (a) { var w = words(a); if (w.length) phrases.push(w); });
    return { raw: q, norm: n, code: digits(q).length >= 3 && /^[\d\s-]+$/.test(String(q).trim()) ? digits(q) : "", phrases: phrases };
  }

  /* doc: {name, hay} where hay is the normalised text of every searchable field, name the normalised name.
     Precompute with prep(). */
  function prep(name, extra, code) {
    var nw = words(name), hw = words(name + " " + extra);
    return { nw: " " + nw.join(" ") + " ", hw: " " + hw.join(" ") + " ", hs: new Set(hw), code: digits(code), nn: nw.join(" ") };
  }
  function score(P, d) {
    if (P.code) {
      if (d.code === P.code) return 3;
      if (d.code && d.code.indexOf(P.code) === 0) return 2;
      return 0;
    }
    var best = 0;
    for (var i = 0; i < P.phrases.length; i++) {
      var w = P.phrases[i], s = 0;
      var ph = " " + w.join(" ") + " ";
      if (d.nn === w.join(" ")) s = 3;
      else if (d.nw.indexOf(ph) >= 0) s = 2;
      else if (w.every(function (x) { return d.hs.has(x); })) s = 1;
      if (s > best) best = s;
      if (best === 3) break;
    }
    return best;
  }
  var api = { parse: parse, prep: prep, score: score, words: words, norm: norm, SYN: SYN };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.PHBSearch = api;
})(this);
