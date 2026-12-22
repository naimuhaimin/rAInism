"""Single-objective GA: cheapest design with annual supply >= target and cost <= budget.

Comparison (feasibility-first, Deb 2000):
  both feasible   -> lower cost wins
  one feasible    -> the feasible one wins
  both infeasible -> smaller violation wins, violation = shortfall/target + overspend/budget
Operators (selectable by name):
  selection : rank (linear), roulette (on 1/f fitness), tournament (binary)
  crossover : one_point, two_point (cut between any genes), block_uniform (whole roof/tank blocks)
  mutation  : random_reset, creep (small steps), block_swap (swap two roofs' or two tanks' blocks)
Elitism (n_elite best copied), duplicate phenotypes removed every generation, fixed generations.
Every random draw comes from one generator seeded by `seed`, so a run is reproducible.
`on_generation(info) -> bool|None`: called once per generation; returning False cancels the run.
Evaluation count per run = every chromosome the GA asks to be scored = pop_size x (generations + 1).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .chromosome import init_population, length, phenotype_key, random_individual, repair
from .fitness import cost, supply_total
from .inputs import Catalogue, Site

SELECTIONS = ("rank", "roulette", "tournament")
CROSSOVERS = ("one_point", "two_point", "block_uniform")
MUTATIONS = ("random_reset", "creep", "block_swap")


@dataclass
class GAConfig:
    pop_size: int = 20
    generations: int = 250
    p_crossover: float = 0.6
    p_mutation: float | None = 0.02          # per gene; None -> 1 / chromosome length
    n_elite: int = 2
    eliminate_duplicates: bool = True
    selection: str = "rank"
    crossover: str = "one_point"
    mutation: str = "random_reset"

    def __post_init__(self):
        if self.selection not in SELECTIONS:
            raise ValueError(f"selection must be one of {SELECTIONS}, got {self.selection!r}")
        if self.crossover not in CROSSOVERS:
            raise ValueError(f"crossover must be one of {CROSSOVERS}, got {self.crossover!r}")
        if self.mutation not in MUTATIONS:
            raise ValueError(f"mutation must be one of {MUTATIONS}, got {self.mutation!r}")
        if self.pop_size < 2 or self.n_elite >= self.pop_size:
            raise ValueError("need pop_size >= 2 and n_elite < pop_size")


class Evaluator:
    """(cost, annual supply) of a chromosome, cached by phenotype. The cache never changes a result.
    `calls` = real simulations, `requests` = every evaluation asked for."""

    def __init__(self, site: Site, cat: Catalogue, rain_mm):
        self.site, self.cat = site, cat
        self.rain = np.asarray(rain_mm, dtype=float)
        self.years = len(self.rain) / 365.0
        self.cache: dict = {}
        self.calls = 0
        self.requests = 0

    def key(self, x) -> tuple:
        return phenotype_key(x, self.site.n_roofs, self.site.n_tanks)

    def __call__(self, x, key=None) -> tuple[float, float]:
        self.requests += 1
        k = self.key(x) if key is None else key
        hit = self.cache.get(k)
        if hit is None:
            self.calls += 1
            hit = (cost(x, self.site, self.cat), supply_total(x, self.site, self.cat, self.rain) / self.years)
            self.cache[k] = hit
        return hit


def violation(c: float, supply: float, target: float, budget: float) -> float:
    return max(0.0, target - supply) / max(target, 1e-9) + max(0.0, c - budget) / max(budget, 1e-9)


def better(a: tuple, b: tuple) -> bool:
    """a, b = (violation, cost). True if a beats b (feasibility-first)."""
    va, ca = a
    vb, cb = b
    if va == 0 and vb == 0:
        return ca < cb
    if va == 0 or vb == 0:
        return va == 0
    return va < vb


def sort_key(v: float, c: float) -> tuple:
    """Ordering consistent with `better`."""
    return (0, c) if v == 0 else (1, v)


def fitness_score(v: float, c: float, budget: float) -> float:
    """Scalar 'higher is better' fitness for roulette: 1/(cost+1) if feasible, else
    0.5/(budget+1)/(1+violation) (always below any feasible design within budget)."""
    if v == 0:
        return 1.0 / (c + 1.0)
    return 0.5 / (budget + 1.0) / (1.0 + v)


# ---------------- crossover ----------------

def crossover_block_uniform(a, b, N, M, rng):
    c1, c2 = a.copy(), b.copy()
    blocks = [slice(2 * i, 2 * i + 2) for i in range(N)] + [slice(2 * N + j, 2 * N + j + 1) for j in range(M)]
    for s in blocks:
        if rng.uniform() < 0.5:
            c1[s], c2[s] = b[s], a[s]
    return c1, c2


def crossover_points(a, b, n_points, rng):
    L = len(a)
    cuts = sorted(rng.choice(np.arange(1, L), size=n_points, replace=False).tolist()) + [L]
    c1, c2 = a.copy(), b.copy()
    swap, prev = False, 0
    for cut in cuts:
        if swap:
            c1[prev:cut], c2[prev:cut] = b[prev:cut], a[prev:cut]
        swap, prev = not swap, cut
    return c1, c2


def crossover(a, b, N, M, kind, rng):
    if kind == "block_uniform":
        return crossover_block_uniform(a, b, N, M, rng)
    return crossover_points(a, b, 1 if kind == "one_point" else 2, rng)


# ---------------- mutation ----------------

def mutate_random_reset(x, N, M, L, pm, rng):
    y = x.copy()
    for i in range(N):
        if rng.uniform() < pm:
            y[2 * i] = rng.integers(0, 2)
        if rng.uniform() < pm:
            y[2 * i + 1] = rng.integers(1, M + 1)
    for j in range(M):
        if rng.uniform() < pm:
            y[2 * N + j] = rng.integers(0, L)
    return y


def mutate_creep(x, N, M, L, pm, rng):
    """Flip a connect bit, move a roof to another tank, volume level +-1 (20%: random jump)."""
    y = x.copy()
    for i in range(N):
        if rng.uniform() < pm:
            y[2 * i] = 1 - y[2 * i]
        if rng.uniform() < pm and M > 1:
            others = [j for j in range(1, M + 1) if j != int(y[2 * i + 1])]
            y[2 * i + 1] = others[int(rng.integers(0, len(others)))]
    for j in range(M):
        if rng.uniform() < pm:
            if rng.uniform() < 0.8:
                y[2 * N + j] += 1 if rng.uniform() < 0.5 else -1
            else:
                y[2 * N + j] = rng.integers(0, L)
    return y


def mutate_block_swap(x, N, M, L, pm, rng):
    """Per roof block (2 genes) with prob 2*pm swap it with another roof's block; per tank gene with
    prob pm swap it with another tank's volume gene."""
    y = x.copy()
    for i in range(N):
        if N > 1 and rng.uniform() < 2 * pm:
            others = [r for r in range(N) if r != i]
            k = others[int(rng.integers(0, len(others)))]
            a, b = slice(2 * i, 2 * i + 2), slice(2 * k, 2 * k + 2)
            y[a], y[b] = y[b].copy(), y[a].copy()
    for j in range(M):
        if M > 1 and rng.uniform() < pm:
            others = [t for t in range(M) if t != j]
            k = others[int(rng.integers(0, len(others)))]
            y[2 * N + j], y[2 * N + k] = y[2 * N + k], y[2 * N + j]
    return y


MUTATORS = {"random_reset": mutate_random_reset, "creep": mutate_creep, "block_swap": mutate_block_swap}


def mutate(x, N, M, L, pm, rng, kind):
    return repair(MUTATORS[kind](x, N, M, L, pm, rng), N, M, L)


# ---------------- run ----------------

@dataclass
class RunResult:
    target: float
    seed: int
    best: np.ndarray
    cost: float
    supply: float
    violation: float
    feasible: bool
    history: list = field(default_factory=list)       # best (violation, cost) per generation 0..G
    generations_run: int = 0
    optimal_generation: int = 0                       # first generation the final best appeared
    evaluations: int = 0                              # requests made by this run
    distinct_designs: int = 0                         # distinct phenotypes this run asked for
    cancelled: bool = False


def run_ga(target: float, ev: Evaluator, cfg: GAConfig | None = None, seed: int = 0,
           on_generation=None) -> RunResult:
    cfg = cfg or GAConfig()
    site = ev.site
    N, M, L = site.n_roofs, site.n_tanks, ev.cat.n_levels
    pm = cfg.p_mutation if cfg.p_mutation is not None else 1.0 / length(N, M)
    budget = site.budget_rm
    rng = np.random.default_rng(seed)
    requests = 0
    keys_seen: set = set()

    def score(P, keys):
        nonlocal requests
        out = []
        for x, k in zip(P, keys):
            requests += 1
            keys_seen.add(k)
            c, s = ev(x, k)
            out.append((violation(c, s, target, budget), c, s))
        return out

    pop = init_population(cfg.pop_size, N, M, L, rng)
    keys = [phenotype_key(x, N, M) for x in pop]
    S = score(pop, keys)
    history = []
    cancelled = False
    n = cfg.pop_size
    for gen in range(cfg.generations + 1):
        order = sorted(range(n), key=lambda i: sort_key(S[i][0], S[i][1]))
        history.append((S[order[0]][0], S[order[0]][1]))
        if on_generation is not None:
            b = order[0]
            go = on_generation({"generation": gen, "generations": cfg.generations, "best_cost": S[b][1],
                                "best_supply": S[b][2], "best_violation": S[b][0],
                                "feasible": S[b][0] == 0, "evaluations": requests})
            if go is False:
                cancelled = True
                break
        if gen == cfg.generations:
            break

        if cfg.selection == "rank":
            w = np.empty(n)
            w[order] = np.arange(n, 0, -1)
            probs = w / w.sum()
        elif cfg.selection == "roulette":
            F = np.array([fitness_score(v, c, budget) for v, c, _ in S])
            probs = F / F.sum()

        def select():
            if cfg.selection == "tournament":
                i, j = rng.integers(0, n, size=2)
                return pop[i] if better(S[i][:2], S[j][:2]) else pop[j]
            return pop[rng.choice(n, p=probs)]

        children = [pop[i].copy() for i in order[:cfg.n_elite]]
        child_keys = [keys[i] for i in order[:cfg.n_elite]]
        seen = set(child_keys)
        attempts = 0
        while len(children) < n:
            p1, p2 = select(), select()
            if rng.uniform() < cfg.p_crossover:
                o1, o2 = crossover(p1, p2, N, M, cfg.crossover, rng)
            else:
                o1, o2 = p1.copy(), p2.copy()
            for o in (o1, o2):
                if len(children) >= n:
                    break
                child = mutate(o, N, M, L, pm, rng, cfg.mutation)
                k = phenotype_key(child, N, M)
                attempts += 1
                if cfg.eliminate_duplicates and k in seen:
                    if attempts <= 20 * n:
                        continue
                    while k in seen:            # give up on offspring: inject a new random design
                        child = random_individual(rng, N, M, L)
                        k = phenotype_key(child, N, M)
                seen.add(k)
                children.append(child)
                child_keys.append(k)
        pop, keys = np.array(children), child_keys
        S = score(pop, keys)

    order = sorted(range(n), key=lambda i: sort_key(S[i][0], S[i][1]))
    b = order[0]
    final = history[-1]
    opt_gen = next(g for g, h in enumerate(history) if h == final)
    return RunResult(target=float(target), seed=int(seed), best=pop[b].copy(), cost=float(S[b][1]),
                     supply=float(S[b][2]), violation=float(S[b][0]), feasible=S[b][0] == 0,
                     history=history, generations_run=len(history) - 1, optimal_generation=opt_gen,
                     evaluations=requests, distinct_designs=len(keys_seen), cancelled=cancelled)
