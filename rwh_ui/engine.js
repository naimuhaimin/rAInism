/* rAInism engine, JavaScript port of rwh_proto (inputs, chromosome, fitness, ga).
   Same 2N+M chromosome, cost model, daily yield-after-spillage balance (1 mm first flush per day, demand split
   by connected roof area), feasibility-first comparison and operators as the Python engine. The random number
   generator differs from numpy's, so GA runs are reproducible from a seed but not identical to Python runs;
   cost and supply of a given design are identical (checked by parity_check.py).
   Works in the browser (window.RWH) and in Node (module.exports). */
(function (root) {
  "use strict";

  // ---------- seeded random numbers (mulberry32) ----------
  function makeRng(seed) {
    let a = ((seed >>> 0) ^ 0x9E3779B9) >>> 0;
    const next = () => {
      a = (a + 0x6D2B79F5) >>> 0;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
    return { uniform: next, int: (lo, hi) => lo + Math.floor(next() * (hi - lo)) };   // int in [lo, hi)
  }

  // ---------- inputs ----------
  /* MSMA 2nd ed. (DID, 2012) Table 6.1 / Example 6.B2 industrial archetype, m3/day */
  function msmaDemand(d) {
    const toilet = d.workers * d.flushesPerWorkerDay * d.litresPerFlush / 1000;
    const garden = d.gardenMinutesPerDay * d.gardenLitresPerMinute / 1000;
    return (d.serveToilet ? toilet : 0) + (d.serveGarden ? garden : 0);
  }

  // ---------- chromosome [c1,t1,...,cN,tN | V1..VM] ----------
  const length = (N, M) => 2 * N + M;

  function decode(x, N, M) {
    const c = [], t = [], v = [], built = new Array(M).fill(false);
    for (let i = 0; i < N; i++) { c.push(Math.round(x[2 * i])); t.push(Math.round(x[2 * i + 1]) - 1); }
    for (let j = 0; j < M; j++) v.push(Math.round(x[2 * N + j]));
    for (let i = 0; i < N; i++) if (c[i] === 1) built[t[i]] = true;
    return { c, t, v, built };
  }

  function repair(x, N, M, L) {
    const y = x.slice();
    const clip = (g, lo, hi) => Math.min(hi, Math.max(lo, Math.round(g)));
    for (let i = 0; i < N; i++) { y[2 * i] = clip(y[2 * i], 0, 1); y[2 * i + 1] = clip(y[2 * i + 1], 1, M); }
    for (let j = 0; j < M; j++) y[2 * N + j] = clip(y[2 * N + j], 0, L - 1);
    return y;
  }

  function phenotypeKey(x, N, M) {
    const d = decode(x, N, M), parts = [];
    for (let i = 0; i < N; i++) parts.push(d.c[i] === 1 ? d.t[i] : -1);
    for (let j = 0; j < M; j++) parts.push(d.built[j] ? d.v[j] : -1);
    return parts.join(",");
  }

  function randomIndividual(rng, N, M, L) {
    const p = rng.uniform(), x = [];
    for (let i = 0; i < N; i++) x.push(rng.uniform() < p ? 1 : 0, rng.int(1, M + 1));
    for (let j = 0; j < M; j++) x.push(rng.int(0, L));
    return x;
  }

  function initPopulation(n, N, M, L, rng) {
    const pop = [], seen = new Set();
    let tries = 0;
    while (pop.length < n) {
      const x = randomIndividual(rng, N, M, L), k = phenotypeKey(x, N, M);
      if (++tries > 1000 * n) throw new Error("could not build enough distinct designs");
      if (seen.has(k)) continue;
      seen.add(k); pop.push(x);
    }
    return pop;
  }

  // ---------- fitness ----------
  function costBreakdown(x, site, cat) {
    const N = site.area.length, M = site.dist[0].length, d = decode(x, N, M);
    let vol = 0, pipeLen = 0, nConn = 0;
    for (let j = 0; j < M; j++) if (d.built[j]) vol += cat.volumes[d.v[j]];
    for (let i = 0; i < N; i++) if (d.c[i] === 1) { pipeLen += site.dist[i][d.t[i]]; nConn++; }
    const tank = vol * cat.pricePerM3, pipe = cat.cPipe * pipeLen, conn = cat.cConn * nConn;
    return { tank, tankVolume: vol, pipe, pipeLength: pipeLen, connection: conn, nConnected: nConn,
             total: tank + pipe + conn };
  }

  /* Daily YAS per built tank: Y = min(D, S_prev); S = min(S_prev + Q, V) - Y; tanks start empty.
     Totals are over the series; annual = total / (days / 365). */
  function simulate(x, site, cat, rain, keepDaily = false) {
    const N = site.area.length, M = site.dist[0].length, d = decode(x, N, M);
    const A = new Array(M).fill(0);
    for (let i = 0; i < N; i++) if (d.c[i] === 1) A[d.t[i]] += site.area[i];
    const Atot = A.reduce((s, v) => s + v, 0);
    const out = { supply: 0, overflow: 0, inflow: 0, demand: site.demand * rain.length, perTank: [],
                  daily: keepDaily ? rain.map(() => ({ supply: 0, storage: 0, overflow: 0 })) : null };
    for (let j = 0; j < M; j++) {
      const V = d.built[j] ? cat.volumes[d.v[j]] : 0;
      const D = Atot > 0 ? site.demand * A[j] / Atot : 0;
      const k = site.runoff * A[j] / 1000;
      let S = 0, Y = 0, O = 0, Q = 0;
      if (A[j] > 0) {
        for (let t = 0; t < rain.length; t++) {
          const r = rain[t] > site.firstFlushMm ? rain[t] - site.firstFlushMm : 0;
          const q = k * r, y = D < S ? D : S, f = S + q, kept = f < V ? f : V;
          O += f - kept; S = kept - y; Y += y; Q += q;
          if (keepDaily) { const e = out.daily[t]; e.supply += y; e.storage += S; e.overflow += f - kept; }
        }
      }
      out.supply += Y; out.overflow += O; out.inflow += Q;
      out.perTank.push({ area: A[j], volume: V, demand: D, supply: Y, overflow: O, inflow: Q, built: d.built[j] });
    }
    return out;
  }

  function evaluate(x, site, cat, rain) {
    const years = rain.length / 365, s = simulate(x, site, cat, rain), cb = costBreakdown(x, site, cat);
    return { cost: cb.total, costBreakdown: cb, supplyM3yr: s.supply / years, demandM3yr: s.demand / years,
             reliability: s.demand > 0 ? s.supply / s.demand : NaN, overflowM3yr: s.overflow / years,
             overflowShare: s.inflow > 0 ? s.overflow / s.inflow : NaN, inflowM3yr: s.inflow / years,
             perTank: s.perTank.map((t) => Object.assign({}, t, { supply: t.supply / years,
               overflow: t.overflow / years, inflow: t.inflow / years })) };
  }

  // ---------- GA ----------
  const SELECTIONS = ["rank", "roulette", "tournament"];
  const CROSSOVERS = ["one_point", "two_point", "block_uniform"];
  const MUTATIONS = ["random_reset", "creep", "block_swap"];

  function violation(cost, supply, target, budget) {
    return Math.max(0, target - supply) / Math.max(target, 1e-9) + Math.max(0, cost - budget) / Math.max(budget, 1e-9);
  }
  function better(a, b) {            // a, b = [violation, cost]
    if (a[0] === 0 && b[0] === 0) return a[1] < b[1];
    if (a[0] === 0 || b[0] === 0) return a[0] === 0;
    return a[0] < b[0];
  }
  const fitnessScore = (v, c, budget) => (v === 0 ? 1 / (c + 1) : 0.5 / (budget + 1) / (1 + v));
  const cmp = (a, b) => { const ka = a.v === 0 ? [0, a.cost] : [1, a.v], kb = b.v === 0 ? [0, b.cost] : [1, b.v];
    return ka[0] - kb[0] || ka[1] - kb[1]; };

  function crossover(a, b, N, M, kind, rng) {
    const c1 = a.slice(), c2 = b.slice();
    if (kind === "block_uniform") {
      const blocks = [];
      for (let i = 0; i < N; i++) blocks.push([2 * i, 2 * i + 2]);
      for (let j = 0; j < M; j++) blocks.push([2 * N + j, 2 * N + j + 1]);
      for (const [lo, hi] of blocks) if (rng.uniform() < 0.5) for (let g = lo; g < hi; g++) { c1[g] = b[g]; c2[g] = a[g]; }
      return [c1, c2];
    }
    const L = a.length, n = kind === "one_point" ? 1 : 2, cuts = new Set();
    while (cuts.size < n) cuts.add(rng.int(1, L));
    let swap = false, prev = 0;
    for (const cut of [...cuts].sort((p, q) => p - q).concat([L])) {
      if (swap) for (let g = prev; g < cut; g++) { c1[g] = b[g]; c2[g] = a[g]; }
      swap = !swap; prev = cut;
    }
    return [c1, c2];
  }

  const MUTATORS = {
    random_reset(x, N, M, L, pm, rng) {
      const y = x.slice();
      for (let i = 0; i < N; i++) {
        if (rng.uniform() < pm) y[2 * i] = rng.int(0, 2);
        if (rng.uniform() < pm) y[2 * i + 1] = rng.int(1, M + 1);
      }
      for (let j = 0; j < M; j++) if (rng.uniform() < pm) y[2 * N + j] = rng.int(0, L);
      return y;
    },
    creep(x, N, M, L, pm, rng) {
      const y = x.slice();
      for (let i = 0; i < N; i++) {
        if (rng.uniform() < pm) y[2 * i] = 1 - y[2 * i];
        if (rng.uniform() < pm && M > 1) {
          const others = []; for (let j = 1; j <= M; j++) if (j !== Math.round(y[2 * i + 1])) others.push(j);
          y[2 * i + 1] = others[rng.int(0, others.length)];
        }
      }
      for (let j = 0; j < M; j++) if (rng.uniform() < pm) {
        if (rng.uniform() < 0.8) y[2 * N + j] += rng.uniform() < 0.5 ? 1 : -1; else y[2 * N + j] = rng.int(0, L);
      }
      return y;
    },
    block_swap(x, N, M, L, pm, rng) {
      const y = x.slice();
      const swap = (p, q, w) => { for (let g = 0; g < w; g++) { const tmp = y[p + g]; y[p + g] = y[q + g]; y[q + g] = tmp; } };
      for (let i = 0; i < N; i++) if (N > 1 && rng.uniform() < 2 * pm) {
        let k = rng.int(0, N - 1); if (k >= i) k++; swap(2 * i, 2 * k, 2);
      }
      for (let j = 0; j < M; j++) if (M > 1 && rng.uniform() < pm) {
        let k = rng.int(0, M - 1); if (k >= j) k++; swap(2 * N + j, 2 * N + k, 1);
      }
      return y;
    },
  };

  class Evaluator {
    constructor(site, cat, rain) {
      Object.assign(this, { site, cat, rain, years: rain.length / 365, cache: new Map(), calls: 0, requests: 0,
                            N: site.area.length, M: site.dist[0].length });
    }
    eval(x, key) {
      this.requests++;
      const k = key || phenotypeKey(x, this.N, this.M);
      let hit = this.cache.get(k);
      if (!hit) {
        this.calls++;
        hit = { cost: costBreakdown(x, this.site, this.cat).total,
                supply: simulate(x, this.site, this.cat, this.rain).supply / this.years };
        this.cache.set(k, hit);
      }
      return hit;
    }
  }

  const DEFAULT_CFG = { popSize: 20, generations: 250, pCrossover: 0.6, pMutation: 0.02, nElite: 2,
    eliminateDuplicates: true, selection: "rank", crossover: "one_point", mutation: "random_reset" };

  /* Generator: yields once per generation (0..G) so a page can draw progress and cancel. */
  function* runGA(target, ev, cfgIn, seed) {
    const cfg = Object.assign({}, DEFAULT_CFG, cfgIn);
    const N = ev.N, M = ev.M, L = ev.cat.volumes.length, budget = ev.site.budget, n = cfg.popSize;
    const pm = cfg.pMutation != null ? cfg.pMutation : 1 / length(N, M);
    const rng = makeRng(seed);
    let evaluations = 0;
    const score = (P) => P.map((x) => { evaluations++; const k = phenotypeKey(x, N, M), r = ev.eval(x, k);
      return { x, key: k, cost: r.cost, supply: r.supply, v: violation(r.cost, r.supply, target, budget) }; });
    let S = score(initPopulation(n, N, M, L, rng));
    const history = [];
    for (let gen = 0; gen <= cfg.generations; gen++) {
      const order = S.map((_, i) => i).sort((i, j) => cmp(S[i], S[j]));
      history.push({ v: S[order[0]].v, cost: S[order[0]].cost });
      yield { gen, generations: cfg.generations, best: S[order[0]], history, evaluations };
      if (gen === cfg.generations) break;
      let probs = null;
      if (cfg.selection === "rank") {
        const w = new Array(n); order.forEach((idx, r) => { w[idx] = n - r; });
        const tot = w.reduce((a, b) => a + b, 0); probs = w.map((v) => v / tot);
      } else if (cfg.selection === "roulette") {
        const F = S.map((s) => fitnessScore(s.v, s.cost, budget)), tot = F.reduce((a, b) => a + b, 0);
        probs = F.map((v) => v / tot);
      }
      const pick = () => {
        if (cfg.selection === "tournament") {
          const i = rng.int(0, n), j = rng.int(0, n);
          return better([S[i].v, S[i].cost], [S[j].v, S[j].cost]) ? S[i].x : S[j].x;
        }
        const r = rng.uniform(); let acc = 0;
        for (let i = 0; i < n; i++) { acc += probs[i]; if (r < acc) return S[i].x; }
        return S[n - 1].x;
      };
      const children = order.slice(0, cfg.nElite).map((i) => S[i].x.slice());
      const seen = new Set(order.slice(0, cfg.nElite).map((i) => S[i].key));
      let attempts = 0;
      while (children.length < n) {
        const p1 = pick(), p2 = pick();
        const pair = rng.uniform() < cfg.pCrossover ? crossover(p1, p2, N, M, cfg.crossover, rng) : [p1.slice(), p2.slice()];
        for (const o of pair) {
          if (children.length >= n) break;
          let child = repair(MUTATORS[cfg.mutation](o, N, M, L, pm, rng), N, M, L);
          let k = phenotypeKey(child, N, M);
          attempts++;
          if (cfg.eliminateDuplicates && seen.has(k)) {
            if (attempts <= 20 * n) continue;
            while (seen.has(k)) { child = randomIndividual(rng, N, M, L); k = phenotypeKey(child, N, M); }
          }
          seen.add(k); children.push(child);
        }
      }
      S = score(children);
    }
    const order = S.map((_, i) => i).sort((i, j) => cmp(S[i], S[j]));
    const best = S[order[0]], fin = history[history.length - 1];
    return { best, history, feasible: best.v === 0, generationsRun: history.length - 1, evaluations,
             optimalGeneration: history.findIndex((h) => h.v === fin.v && h.cost === fin.cost) };
  }

  function runToEnd(target, ev, cfg, seed) {
    const it = runGA(target, ev, cfg, seed);
    let r = it.next();
    while (!r.done) r = it.next();
    return r.value;
  }

  const API = { makeRng, msmaDemand, length, decode, repair, phenotypeKey, randomIndividual, initPopulation,
    costBreakdown, simulate, evaluate, violation, better, fitnessScore, crossover, MUTATORS, Evaluator, runGA,
    runToEnd, DEFAULT_CFG, SELECTIONS, CROSSOVERS, MUTATIONS };
  if (typeof module !== "undefined" && module.exports) module.exports = API;
  else root.RWH = API;
})(typeof window !== "undefined" ? window : globalThis);
