// Search engine tests. Structural tests on synthetic lines always run; content tests run on results/ when it exists.
const S = require("../search.js");
const fs = require("fs"), path = require("path");
let fails = [];
const ok = (c, m) => { if (!c) fails.push(m); };
const docs = [
  ["Pantawid Pamilyang Pilipino Program (Implementation of Conditional Cash Transfer)", "Office of the Secretary Department of Social Welfare and Development (DSWD)", "310100100001000"],
  ["Construction of Flood Control Structure, Barangay Teppang, Bacarra, Ilocos Norte", "Office of the Secretary Department of Public Works and Highways (DPWH)", "320102107347000"],
  ["Operation of Schools - Elementary (Kinder to Grade 6)", "Department of Education (DepEd)", "310400100002000"],
  ["Philippine Health Insurance Corporation subsidy", "Budgetary Support to Government Corporations", "310100100001000"]
].map(d => S.prep(d[0], d[1], d[2]));
const top = q => { const P = S.parse(q); return docs.map((d, i) => [i, S.score(P, d)]).filter(x => x[1]).sort((a, b) => b[1] - a[1]).map(x => x[0]); };
ok(top("4Ps")[0] === 0, "4Ps finds Pantawid");
ok(top("flood control")[0] === 1, "flood control finds the DPWH project");
ok(top("floods")[0] === 1, "plural matches singular");
ok(top("school")[0] === 2, "school finds Operation of Schools");
ok(top("320102107347000")[0] === 1, "exact PAP code");
ok(top("3201021").includes(1), "PAP code prefix");
ok(top("philhealth")[0] === 3, "PhilHealth alias");
ok(top("the of and").length === 0, "stopwords alone match nothing");
const res = path.join(__dirname, "..", "results");
if (fs.existsSync(path.join(res, "meta.json"))) {
  const meta = JSON.parse(fs.readFileSync(path.join(res, "meta.json")));
  const ag = JSON.parse(fs.readFileSync(path.join(res, "agencies.json"))).rows;
  const L = JSON.parse(fs.readFileSync(path.join(res, "lines", meta.default_edition + ".json"))).rows;
  const D = L.map(r => S.prep(r[2], ag[r[0]][5] + " " + ag[r[0]][3] + " " + (r[9] || ""), r[1]));
  const find = q => { const P = S.parse(q); return L.filter((r, i) => S.score(P, D[i])); };
  for (const [q, want] of [["4Ps", /pantawid/i], ["flood control", /flood/i], ["philhealth", /health insurance/i], ["DepEd", /./]]) {
    const f = find(q); ok(f.length && f.some(r => want.test(r[2] + " " + ag[r[0]][5] + ag[r[0]][3])), `content: "${q}" finds a matching line in ${meta.default_edition}`);
  }
}
if (fails.length) { console.log("SEARCH TESTS FAILED:\n  " + fails.join("\n  ")); process.exit(1); }
console.log("search tests passed");
