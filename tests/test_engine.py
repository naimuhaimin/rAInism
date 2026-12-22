"""P2 engine tests (rwh_proto). Fixtures are the demo site + synthetic rain (test-only)."""
import numpy as np
import pytest

from rwh_proto.chromosome import decode, init_population, length, phenotype_key, repair
from rwh_proto.exhaustive import count_designs, enumerate_all, exact_min_cost
from rwh_proto.fitness import cost_breakdown, evaluate, simulate, supply_total
from rwh_proto.fixtures import demo_catalogue, demo_site, synthetic_rainfall
from rwh_proto.ga import (CROSSOVERS, MUTATIONS, SELECTIONS, Evaluator, GAConfig, better, crossover_block_uniform,
                          fitness_score, mutate, crossover, run_ga)
from rwh_proto.inputs import Catalogue, Site, load_site_csv, msma_demand_m3d

SITE, CAT = demo_site(), demo_catalogue()
N, M, L = SITE.n_roofs, SITE.n_tanks, CAT.n_levels
# BLUEPRINT P2 worked example (19 genes)
EXAMPLE = np.array([1, 2, 0, 3, 1, 2, 1, 1, 0, 1, 1, 2, 1, 2, 0, 2, 7, 3, 5], dtype=float)


def test_length_19():
    assert length(N, M) == len(EXAMPLE) == 19


def test_case_study_csv_matches_demo_layout():
    from experiments import ROOT
    s = load_site_csv(ROOT / "data" / "sites" / "case_study_8x3.csv", demand_m3d=1.0)
    assert np.array_equal(s.dist, SITE.dist) and np.array_equal(s.roof_area, SITE.roof_area)
    assert s.roof_ids[0] == "R1" and s.tank_ids == ["T1", "T2", "T3"]


def test_msma_demand():
    # 300 workers x 5 flushes x 9 L + 40 min x 20 L/min (MSMA 2012 Ex. 6.B2 archetype)
    assert msma_demand_m3d(300, 5, 9, 40, 20) == pytest.approx((300 * 5 * 9 + 40 * 20) / 1000)
    assert msma_demand_m3d(300, 5, 9, 40, 20, serve_garden=False) == pytest.approx(300 * 5 * 9 / 1000)


def test_decode_example():
    d = decode(EXAMPLE, N, M)
    assert list(d.built) == [True, True, False]
    assert [i + 1 for i in range(N) if d.c[i] == 1 and d.t[i] == 1] == [1, 3, 6, 7]
    assert [i + 1 for i in range(N) if d.c[i] == 1 and d.t[i] == 0] == [4]


def test_worked_example_cost():
    """Regression vs OLD-RESEARCH test_proto.py (values confirmed by running this engine first)."""
    b = cost_breakdown(EXAMPLE, SITE, CAT)
    assert b["tank"] == (40 + 20) * 400
    assert b["pipe_length_m"] == 97 and b["pipe"] == 4_850
    assert b["connection"] == 5 * 1_500
    assert b["total"] == 36_350


def test_worked_example_five_day_tank2():
    r = simulate(EXAMPLE, SITE, CAT, np.array([0, 12, 30, 0, 2], dtype=float))
    assert r.demand[0, 1] == pytest.approx(16 * 4700 / 5650)
    assert r.supply[:, 1].sum() == pytest.approx(20.0, abs=1e-9)
    assert r.overflow[:, 1].sum() == pytest.approx(139.8, abs=1e-9)


def test_mass_balance_every_day():
    rain = synthetic_rainfall(seed=1)
    for x in init_population(50, N, M, L, np.random.default_rng(3)):
        r = simulate(x, SITE, CAT, rain)
        assert r.max_balance_error < 1e-9
        # explicit daily check on the totals too
        lhs = r.inflow.sum(0) - r.supply.sum(0) - r.overflow.sum(0)
        assert np.allclose(lhs, r.storage[-1])


def test_zero_volume_gives_zero_supply():
    zero = Catalogue(vol_table_m3=np.zeros(L), price_per_m3=400, c_pipe=50, c_conn=1500)
    assert simulate(EXAMPLE, SITE, zero, synthetic_rainfall()).supply.sum() == 0


def test_huge_volume_gives_zero_overflow():
    big = Catalogue(vol_table_m3=CAT.vol_table_m3 * 1e6, price_per_m3=400, c_pipe=50, c_conn=1500)
    assert simulate(EXAMPLE, SITE, big, synthetic_rainfall()).overflow.sum() == 0


def test_zero_rain_gives_zero_supply():
    assert simulate(EXAMPLE, SITE, CAT, np.zeros(365)).supply.sum() == 0


def test_first_flush_removes_small_rain():
    assert simulate(EXAMPLE, SITE, CAT, np.full(30, SITE.first_flush_mm)).inflow.sum() == 0


def test_constant_rain_hand_calculation():
    """1 roof, 1 tank. Q = (rain - ff) x A / 1000 per day, D < Q, V >= 2Q - D: day 1 fills, then
    D supplied every day; overflow from day 3 on = (S + Q) - V."""
    A, rain, ff, D, V, T = 1000.0, 6.0, 1.0, 3.0, 10.0, 7
    site = Site(roof_area=[A], dist=[[10.0]], demand_m3d=D, runoff=1.0, first_flush_mm=ff)
    cat = Catalogue(vol_table_m3=[V], price_per_m3=400, c_pipe=50, c_conn=1500)
    x = np.array([1, 1, 0], dtype=float)
    r = simulate(x, site, cat, np.full(T, rain))
    Q = (rain - ff) * A / 1000
    assert r.supply.sum() == pytest.approx(D * (T - 1))
    S_steady = V - D
    assert r.storage[-1, 0] == pytest.approx(S_steady)
    assert r.overflow.sum() == pytest.approx((T - 2) * (S_steady + Q - V))
    e = evaluate(x, site, cat, np.full(T, rain))
    assert e["reliability"] == pytest.approx(D * (T - 1) / (D * T))       # volumetric


def test_nothing_connected_costs_and_supplies_nothing():
    x = EXAMPLE.copy(); x[0:2 * N:2] = 0
    e = evaluate(x, SITE, CAT, synthetic_rainfall())
    assert e["cost"] == 0 and e["supply_m3yr"] == 0


def test_supply_total_matches_simulate():
    rain = synthetic_rainfall(seed=2)
    for x in init_population(100, N, M, L, np.random.default_rng(9)):
        assert supply_total(x, SITE, CAT, rain) == pytest.approx(simulate(x, SITE, CAT, rain).supply.sum(), abs=1e-6)


def test_repair_keeps_genes_in_range():
    rng = np.random.default_rng(0)
    for _ in range(200):
        y = repair(rng.uniform(-5, 20, size=19), N, M, L)
        assert set(y[0:2 * N:2]) <= {0, 1}
        assert y[1:2 * N:2].min() >= 1 and y[1:2 * N:2].max() <= M
        assert y[2 * N:].min() >= 0 and y[2 * N:].max() <= L - 1


def test_dormant_genes_do_not_change_cost_or_key():
    x = EXAMPLE.copy()
    y = x.copy()
    y[3] = 1            # roof 2 (off): tank gene changed
    y[2 * N + 2] = 0    # tank 3 (not built): volume gene changed
    assert cost_breakdown(x, SITE, CAT)["total"] == cost_breakdown(y, SITE, CAT)["total"]
    assert phenotype_key(x, N, M) == phenotype_key(y, N, M)
    rain = synthetic_rainfall()
    assert supply_total(x, SITE, CAT, rain) == supply_total(y, SITE, CAT, rain)


def test_population_distinct_and_valid():
    pop = init_population(200, N, M, L, np.random.default_rng(0))
    assert pop.shape == (200, 19)
    for x in pop:
        assert np.array_equal(repair(x, N, M, L), x)
    assert len({phenotype_key(x, N, M) for x in pop}) == 200


@pytest.mark.parametrize("kind", MUTATIONS)
def test_mutation_keeps_validity(kind):
    rng = np.random.default_rng(1)
    for x in init_population(50, N, M, L, rng):
        y = mutate(x, N, M, L, 0.5, rng, kind)
        assert np.array_equal(repair(y, N, M, L), y)


@pytest.mark.parametrize("kind", CROSSOVERS)
def test_crossover_keeps_validity_and_genes(kind):
    rng = np.random.default_rng(2)
    pop = init_population(40, N, M, L, rng)
    for a, b in zip(pop[::2], pop[1::2]):
        c1, c2 = crossover(a, b, N, M, kind, rng)
        assert np.array_equal(repair(c1, N, M, L), c1) and np.array_equal(repair(c2, N, M, L), c2)
        assert np.array_equal(np.sort(np.stack([c1, c2]), 0), np.sort(np.stack([a, b]), 0))


def test_block_crossover_never_splits_a_roof_block():
    rng = np.random.default_rng(0)
    a, b = np.zeros(19), np.ones(19)
    for _ in range(50):
        c1, _ = crossover_block_uniform(a, b, N, M, rng)
        assert all(c1[2 * i] == c1[2 * i + 1] for i in range(N))


def test_feasibility_first_ordering():
    assert better((0, 35_000), (0, 40_000))
    assert better((0, 40_000), (0.05, 30_000))
    assert better((0.01, 50_000), (0.2, 10_000))
    assert not better((0.2, 10_000), (0, 99_000))
    B = SITE.budget_rm
    assert fitness_score(0, B, B) > fitness_score(1e-9, 0, B)


@pytest.mark.parametrize("sel", SELECTIONS)
@pytest.mark.parametrize("cx", CROSSOVERS)
@pytest.mark.parametrize("mut", MUTATIONS)
def test_every_operator_combination(sel, cx, mut):
    ev = Evaluator(SITE, CAT, synthetic_rainfall(seed=0))
    r = run_ga(2000, ev, GAConfig(pop_size=12, generations=5, selection=sel, crossover=cx, mutation=mut), seed=1)
    assert np.array_equal(repair(r.best, N, M, L), r.best)
    assert r.evaluations == 12 * 6 and r.generations_run == 5
    assert 0 <= r.optimal_generation <= 5


def test_same_seed_same_result_and_cache_independent():
    rain = synthetic_rainfall(seed=0)
    cfg = GAConfig(pop_size=16, generations=20)
    a = run_ga(3000, Evaluator(SITE, CAT, rain), cfg, seed=7)
    ev = Evaluator(SITE, CAT, rain)
    run_ga(1000, ev, cfg, seed=99)                      # warm the cache with another run
    b = run_ga(3000, ev, cfg, seed=7)
    assert np.array_equal(a.best, b.best) and a.cost == b.cost and a.history == b.history
    c = run_ga(3000, Evaluator(SITE, CAT, rain), cfg, seed=8)
    assert a.history != c.history or not np.array_equal(a.best, c.best)


def test_callback_progress_and_cancel():
    ev = Evaluator(SITE, CAT, synthetic_rainfall(seed=0))
    seen = []
    r = run_ga(2000, ev, GAConfig(pop_size=10, generations=30), seed=0,
               on_generation=lambda info: seen.append(info["generation"]) or info["generation"] < 4)
    assert r.cancelled and seen == [0, 1, 2, 3, 4] and r.generations_run == 4


def test_no_duplicate_phenotypes_in_population():
    ev = Evaluator(SITE, CAT, synthetic_rainfall(seed=0))
    pops = []

    def cb(info):
        pops.append(info)
    run_ga(2500, ev, GAConfig(pop_size=20, generations=10), seed=3, on_generation=cb)
    assert len(pops) == 11


def test_design_count_formula_matches_enumeration():
    for n, m in [(1, 1), (2, 2), (3, 2)]:
        ev = Evaluator(SITE.subset(n, m), CAT, synthetic_rainfall(seed=0))
        all_cs = enumerate_all(ev)
        assert len(all_cs) == count_designs(n, m, L) == ev.calls     # every design distinct


def test_ga_finds_exact_optimum_on_tiny_site():
    site = SITE.subset(1, 1)
    ev = Evaluator(site, CAT, synthetic_rainfall(seed=0))
    all_cs = enumerate_all(ev)
    T = 0.5 * all_cs[:, 1].max()
    # OLD-RESEARCH test used its GAConfig defaults (tournament, block_uniform, creep, pc 0.9, pm 1/L)
    cfg = GAConfig(pop_size=10, generations=20, selection="tournament", crossover="block_uniform",
                   mutation="creep", p_crossover=0.9, p_mutation=None)
    for seed in range(5):
        r = run_ga(T, ev, cfg, seed=seed)
        assert r.feasible and r.cost == exact_min_cost(all_cs, T, site.budget_rm)
