"""Validation of inspection rankings with capture curves (pre-registered design).

Inspection units
- shadow patches: connected components of S (8-neighbourhood);
- feeders: all built-up cells assigned to the feeder (within a maximum distance);
- "tail": built-up area that a strategy does not rank, inspected in random
  order (linear contribution, i.e. the expected value).
Inside a unit, inspection is treated as random: in the unit where the budget
runs out, the capture is proportional to the inspected fraction.

Strategies
- shadow: shadow patches by area (largest first), then the rest at random;
- hierarchical: eligible feeders by NTL% (descending), patches by area inside;
- ntl: all built-up land of the eligible feeders, feeders by NTL% (descending);
- random: expected value equals the budget.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd
from scipy import ndimage

SUB_RE = re.compile(r"^[A-Z]+")


def substation(ctmt: str) -> str:
    """Substation code: the leading capital letters of the feeder code."""
    m = SUB_RE.match(str(ctmt))
    return m.group(0) if m else str(ctmt)


def make_split(substations, seed: int) -> pd.DataFrame:
    """Random half split of the substations (calibration x validation)."""
    subs = np.array(sorted(set(substations)))
    rng = np.random.default_rng(seed)
    perm = rng.permutation(len(subs))
    half = len(subs) // 2
    grp = np.where(np.isin(np.arange(len(subs)), perm[:half]), "calibration", "validation")
    return pd.DataFrame({"substation": subs, "group": grp})


def label_patches(s_mask: np.ndarray) -> np.ndarray:
    lab, _ = ndimage.label(s_mask, structure=np.ones((3, 3), dtype=bool))
    return lab


def load_feeder_losses(csv_path) -> pd.DataFrame:
    """Feeder loss table: columns `feeder` (same code as CTMT in the BDGD),
    `ntl_pct` (non-technical losses as a fraction of injected energy) and
    `eligible` (1/0 or true/false). Returns it indexed by feeder."""
    d = pd.read_csv(csv_path, dtype={"feeder": str})
    d["feeder"] = d.feeder.str.strip()
    d["eligible"] = d.eligible.astype(str).str.lower().isin(["1", "true", "yes"])
    return d.drop_duplicates("feeder").set_index("feeder")[["ntl_pct", "eligible"]]


# ------------------------------------------------------------------ units
def unit_tables(u_pix_patch, u_pix_feeder, u_pix_sub, u_pix_target, losses: pd.DataFrame,
                min_patch_px: int = 1):
    """Unit tables from per-cell vectors of built-up land.

    u_pix_patch: shadow patch id (0 = built-up cell outside the shadow)
    u_pix_feeder: assigned feeder (within the maximum distance) or ""
    u_pix_sub: substation of the nearest pole (no distance limit)
    u_pix_target: target weight in the cell (1 inside a settlement polygon;
                  number of complaints)
    """
    df = pd.DataFrame({"patch": u_pix_patch, "feeder": u_pix_feeder, "sub": u_pix_sub,
                       "t": u_pix_target})
    df["px"] = 1
    sh = df[df.patch > 0]
    pt = sh.groupby("patch").agg(px=("px", "sum"), t=("t", "sum"))

    def majority(col):
        c = sh[sh[col] != ""].groupby(["patch", col]).size().reset_index(name="n")
        c = c.sort_values(["patch", "n", col], ascending=[True, False, True]).drop_duplicates("patch")
        return c.set_index("patch")[col]

    pt["sub"] = majority("sub")
    pt["feeder"] = majority("feeder").reindex(pt.index).fillna("")
    pt = pt[pt.px >= min_patch_px]
    fd = df[df.feeder != ""].groupby(["feeder", "sub"]).agg(px=("px", "sum"), t=("t", "sum")).reset_index()
    tot = df.groupby("sub").agg(px=("px", "sum"), t=("t", "sum"))
    ntl = losses["ntl_pct"].where(losses["eligible"].fillna(False).astype(bool))
    pt = pt.reset_index()
    pt["ntl"] = pt.feeder.map(ntl)
    fd["ntl"] = fd.feeder.map(ntl)
    return pt, fd, tot


def _orders(pt, fd, subs_w):
    p = pt[pt["sub"].isin(subs_w.index)].copy()
    p["w"] = p["sub"].map(subs_w)
    f = fd[fd["sub"].isin(subs_w.index) & fd.ntl.notna()].copy()
    f["w"] = f["sub"].map(subs_w)
    return {
        "shadow": p.sort_values(["px", "patch"], ascending=[False, True]),
        "hierarchical": p[p.ntl.notna()].sort_values(["ntl", "feeder", "px", "patch"],
                                                      ascending=[False, True, False, True]),
        "ntl": f.sort_values(["ntl", "feeder", "sub"], ascending=[False, True, True]),
    }


def _cum(o, total_px, total_t):
    px, t = (o.px * o.w).to_numpy(float), (o.t * o.w).to_numpy(float)
    px = np.concatenate([px, [total_px - px.sum()]])
    t = np.concatenate([t, [total_t - t.sum()]])
    cx = np.concatenate([[0], np.cumsum(px)]) / total_px
    cy = np.concatenate([[0], np.cumsum(t)]) / max(total_t, 1e-12)
    return cx, cy


def strategy_curves(pt, fd, tot, subs_w: pd.Series, budgets):
    """Captures at the budgets and AUC of each strategy for a weighted set of
    substations (`subs_w`: substation -> multiplicity; >1 in the bootstrap)."""
    budgets = np.asarray(budgets, dtype=float)
    w_tot = tot.reindex(subs_w.index).fillna(0).mul(subs_w, axis=0)
    total_px, total_t = float(w_tot.px.sum()), float(w_tot.t.sum())
    out = {}
    for k, o in _orders(pt, fd, subs_w).items():
        cx, cy = _cum(o, total_px, total_t)
        out[k] = (np.interp(budgets, cx, cy), float(np.trapezoid(cy, cx)))
    out["random"] = (budgets.copy(), 0.5)
    out["_totals"] = (total_px, total_t)
    return out


def curve_xy(pt, fd, tot, subs, n: int = 1001) -> dict:
    """Capture curves sampled on a regular grid of inspected fractions (figures)."""
    w = pd.Series(1, index=list(subs))
    w_tot = tot.reindex(w.index).fillna(0)
    total_px, total_t = float(w_tot.px.sum()), float(w_tot.t.sum())
    grid = np.linspace(0, 1, n)
    out = {"x": grid}
    for k, o in _orders(pt, fd, w).items():
        cx, cy = _cum(o, total_px, total_t)
        out[k] = np.interp(grid, cx, cy)
    return out


def random_ci(n_pix: int, target_pix_weights: np.ndarray, budget: float, draws: int, seed: int):
    """95% interval of random capture at a budget: draw round(budget * n_pix)
    cells without replacement; only cells with target matter (hypergeometric)."""
    rng = np.random.default_rng(seed)
    k = int(round(budget * n_pix))
    w = target_pix_weights[target_pix_weights > 0].astype(float)
    M, tot = len(w), w.sum()
    vals = np.empty(draws)
    for i in range(draws):
        n_sel = rng.hypergeometric(M, n_pix - M, k)
        vals[i] = w[rng.choice(M, n_sel, replace=False)].sum() / tot if tot > 0 else 0
    return float(vals.mean()), float(np.quantile(vals, 0.025)), float(np.quantile(vals, 0.975))


def bootstrap(pt, fd, tot, subs: list[str], budget: float, reps: int, seed: int):
    """Substation bootstrap (resampling with replacement): 95% intervals of the
    capture at the budget for each strategy and of the differences to NTL%."""
    rng = np.random.default_rng(seed)
    subs = np.asarray(subs)
    rows = []
    for _ in range(reps):
        s = pd.Series(rng.choice(subs, len(subs), replace=True)).value_counts()
        r = strategy_curves(pt, fd, tot, s, [budget])
        rows.append({k: r[k][0][0] for k in ("shadow", "hierarchical", "ntl")})
    b = pd.DataFrame(rows)
    b["shadow_minus_ntl"] = b.shadow - b.ntl
    b["hierarchical_minus_ntl"] = b.hierarchical - b.ntl
    return {c: [round(float(b[c].quantile(0.025)), 4), round(float(b[c].quantile(0.975)), 4)] for c in b.columns}


def label_cells(lin: np.ndarray, width: int) -> np.ndarray:
    """Connected components (8-neighbourhood) of a sparse set of grid cells.

    `lin`: sorted linear indices (row * width + col) of the foreground cells.
    Returns labels 1..n in the same order as `lin`, numbered in raster order of
    each component's first cell, which is the numbering of
    scipy.ndimage.label. Memory grows with the number of foreground cells, not
    with the grid, so a state-wide 10 m map fits in a few GB."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    lin = np.asarray(lin, dtype=np.int64)
    n = len(lin)
    if n == 0:
        return np.zeros(0, dtype=np.int64)
    col = lin % width
    src, dst = [], []
    for dr, dc in ((0, 1), (1, -1), (1, 0), (1, 1)):
        ok = (col + dc >= 0) & (col + dc < width)
        nb = lin[ok] + dr * width + dc
        j = np.searchsorted(lin, nb)
        j[j == n] = n - 1
        hit = lin[j] == nb
        src.append(np.flatnonzero(ok)[hit]); dst.append(j[hit])
    src, dst = np.concatenate(src), np.concatenate(dst)
    g = coo_matrix((np.ones(len(src), dtype=np.int8), (src, dst)), shape=(n, n))
    _, comp = connected_components(g, directed=False)
    # renumber by first appearance (lin is sorted, so first index = raster order)
    first = np.full(comp.max() + 1, n, dtype=np.int64)
    np.minimum.at(first, comp, np.arange(n))
    rank = np.empty_like(first)
    rank[np.argsort(first, kind="stable")] = np.arange(1, len(first) + 1)
    return rank[comp]
