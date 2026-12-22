"""GA settings used by e3/ec/e1/e4: the e2 winner of the same run folder (or a hand-set dict),
stored in raw/<block>_settings.csv so a report never needs to recompute them."""
from __future__ import annotations

from . import config as C

FIELDS = ["param", "value", "source"]
KEYS = C.GA_PARAMS + ("generations",)


def resolve(ctx, block: str) -> tuple[dict, str]:
    g = ctx.cfg[block]["ga"]
    if g == "from_e2":
        from .e2_tuning import chain
        try:
            return chain(ctx.cfg, ctx.rf)[1], "e2 winner (this run)"
        except C.ConfigError as e:
            raise C.ConfigError(f"{block}.ga is 'from_e2' but {e}") from None
    s = {k: g[k] for k in C.GA_PARAMS}
    s["generations"] = int(g.get("generations", ctx.cfg["ga_defaults"]["generations"]))
    return s, "set by hand in config"


def write(ctx, block: str, generations: int | None = None) -> dict:
    s, source = resolve(ctx, block)
    if generations is not None:
        s = dict(s, generations=int(generations))
        source += f"; generations set to {generations} for this check"
    ctx.rf.write_raw(f"{block}_settings", FIELDS, [dict(param=k, value=str(s[k]), source=source) for k in KEYS])
    ctx.log(f"  {block} settings ({source}): {C.config_text(s)}")
    return s


def read(rf, block: str) -> tuple[dict, str]:
    rows = rf.read_raw(f"{block}_settings")
    conv = {"pop_size": int, "generations": int, "p_crossover": float, "p_mutation": float}
    return ({r["param"]: conv.get(r["param"], str)(r["value"]) for r in rows}, rows[0]["source"] if rows else "")
