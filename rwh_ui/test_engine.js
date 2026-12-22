// node rwh_ui/test_engine.js [parity.json]   (the parity file is written by parity_check.py)
const path = require("path"), fs = require("fs");
const R = require(path.join(__dirname, "engine.js"));
let fails = 0;
const check = (name, got, want, tol) => {
  const ok = Math.abs(got - want) <= tol; if (!ok) fails++;
  console.log((ok ? "PASS " : "FAIL ") + name + ": got " + got + ", want " + want);
};
// worked example on the demo fixture (OLD-RESEARCH test values; Python engine gives the same)
const demo = { area: [1200, 800, 1500, 950, 700, 1100, 900, 1300],
  dist: [[15, 40, 85], [30, 25, 60], [50, 10, 45], [12, 55, 90], [65, 35, 20], [70, 15, 30], [80, 20, 25], [95, 50, 10]],
  runoff: 0.85, firstFlushMm: 1.0, demand: 16, budget: 150000 };
const cat = { volumes: Array.from({ length: 12 }, (_, i) => 5 * (i + 1)), pricePerM3: 400, cPipe: 50, cConn: 1500 };
const EX = [1, 2, 0, 3, 1, 2, 1, 1, 0, 1, 1, 2, 1, 2, 0, 2, 7, 3, 5];
check("worked example cost", R.costBreakdown(EX, demo, cat).total, 36350, 0);
const s5 = R.simulate(EX, demo, cat, [0, 12, 30, 0, 2]);
check("worked example T2 supply", s5.perTank[1].supply, 20.0, 1e-9);
check("worked example T2 overflow", s5.perTank[1].overflow, 139.8, 1e-9);
// GA smoke: every operator combination keeps genes valid
const ev = new R.Evaluator(demo, cat, Array.from({ length: 365 }, (_, i) => (i % 3 === 0 ? 12 : 0)));
for (const s of R.SELECTIONS) for (const c of R.CROSSOVERS) for (const m of R.MUTATIONS) {
  const r = R.runToEnd(1500, ev, { popSize: 10, generations: 5, selection: s, crossover: c, mutation: m }, 3);
  const ok = JSON.stringify(R.repair(r.best.x, 8, 3, 12)) === JSON.stringify(r.best.x) && r.evaluations === 60;
  if (!ok) { fails++; console.log(`FAIL GA ${s}/${c}/${m}`); }
}
console.log("PASS GA runs for all 27 operator combinations (valid genes, 60 evaluations each)");
const a = R.runToEnd(2000, ev, {}, 5).best.cost, b = R.runToEnd(2000, new R.Evaluator(demo, cat, ev.rain), {}, 5).best.cost;
check("same seed, same result", a, b, 0);
const file = process.argv[2];
if (file && fs.existsSync(file)) {
  const P = JSON.parse(fs.readFileSync(file));
  let mc = 0, ms = 0, mo = 0, mi = 0;
  for (const cs of P.cases) {
    const s = R.simulate(cs.x, P.site, P.cat, P.rain);
    mc = Math.max(mc, Math.abs(R.costBreakdown(cs.x, P.site, P.cat).total - cs.cost));
    ms = Math.max(ms, Math.abs(s.supply - cs.supply));
    mo = Math.max(mo, Math.abs(s.overflow - cs.overflow));
    mi = Math.max(mi, Math.abs(s.inflow - cs.inflow));
  }
  check(`max cost diff vs Python (${P.cases.length} case-study designs, JPS 2024 rain)`, mc, 0, 1e-6);
  check("max supply diff vs Python (m3)", ms, 0, 1e-6);
  check("max overflow diff vs Python (m3)", mo, 0, 1e-6);
  check("max inflow diff vs Python (m3)", mi, 0, 1e-6);
}
console.log(fails ? fails + " FAILED" : "ALL PASSED");
process.exit(fails ? 1 : 0);
