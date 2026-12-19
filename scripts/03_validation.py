#!/usr/bin/env python3
"""Pre-registered validation of the shadow map against utility data.

Needs data that are NOT distributed with this repository (data/README.md):
settlement polygons, substantiated complaints (lat, long) and the feeder loss
table. Substations are split in two halves with the configured seed; results
are reported on the validation half (or on all substations with --group all).

Targets
- settlements: built-up cells whose centre falls inside a settlement polygon;
- complaints: substantiated complaints with a unique coordinate (complaints
  that share a coordinate with another one are dropped), counted per cell.

Outputs (in paths.results): validation_<group>.json, validation_<group>.csv
(captures at the budgets, AUC, bootstrap and random intervals) and
capture_curves_<group>.csv. All outputs are aggregates over substations.

Usage: python scripts/03_validation.py --config config/config.yaml [--group all]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cadastral_shadows import config, coverage, validation  # noqa: E402


def common_inputs(cfg: dict) -> dict:
    """Per-cell vectors of built-up land inside the service area: substation
    (nearest pole, no limit), feeder (nearest pole within the maximum distance),
    settlement target, complaint target and shadow patch."""
    import geopandas as gpd
    import rasterio
    import rasterio.windows
    from pyproj import Transformer
    from rasterio.features import rasterize
    from scipy.spatial import cKDTree

    p, paths = cfg["params"], cfg["paths"]
    res = p["grid_resolution_m"]
    out = Path(config.resolve(cfg, paths["outputs"]))
    # The rasters are read in strips of rows and only built-up cells are kept,
    # so memory grows with the built-up area, not with the grid.
    g = gpd.read_file(config.resolve(cfg, paths["settlements"]), on_invalid="ignore")
    g = g[g.geometry.notna()].copy(); g["geometry"] = g.make_valid(); g = g.to_crs(p["crs_equal_area"])
    rows_, cols_, sflag, tset = [], [], [], []
    with rasterio.open(out / f"built_up_{res}m.tif") as fu, rasterio.open(out / f"shadow_{res}m.tif") as fs:
        tr, shape = fu.transform, fu.shape
        step = 2048
        for r0 in range(0, shape[0], step):
            win = rasterio.windows.Window(0, r0, shape[1], min(step, shape[0] - r0))
            u = fu.read(1, window=win); s = fs.read(1, window=win)
            occ = (u == 1) & (s != 255)
            rr, cc = np.nonzero(occ)
            if len(rr) == 0:
                continue
            wtr = rasterio.windows.transform(win, tr)
            gb = g.cx[wtr.c:wtr.c + shape[1] * tr.a, wtr.f + win.height * tr.e:wtr.f]
            st = rasterize(((geom, 1) for geom in gb.geometry), out_shape=occ.shape, transform=wtr,
                           fill=0, dtype="uint8") if len(gb) else np.zeros(occ.shape, "uint8")
            rows_.append((rr + r0).astype(np.int32)); cols_.append(cc.astype(np.int32))
            sflag.append(s[rr, cc] == 1); tset.append(st[rr, cc].astype(np.int64))
    ur, uc = np.concatenate(rows_), np.concatenate(cols_)
    sflag, t_set = np.concatenate(sflag), np.concatenate(tset)
    del rows_, cols_, tset
    lin = ur.astype(np.int64) * shape[1] + uc      # row-major, hence sorted
    patch = np.zeros(len(ur), dtype=np.int64)
    patch[sflag] = validation.label_cells(lin[sflag], shape[1])
    pts = coverage.load_points(config.resolve(cfg, paths["poles"]), p["crs_equal_area"])
    pts = pts[pts["TOTAL"].fillna(0) + pts.get("TOTAL_MT", 0) >= p["min_customers"]].reset_index(drop=True)
    tree = cKDTree(np.column_stack([pts.x.to_numpy(), pts.y.to_numpy()]))
    ux = tr.c + (uc + 0.5) * tr.a
    uy = tr.f + (ur + 0.5) * tr.e
    d, i = tree.query(np.column_stack([ux, uy]), k=1, workers=-1)
    ctmt = pts.CTMT.astype(str).to_numpy()
    subs_pts = np.array([validation.substation(c) for c in ctmt], dtype=object)
    u_sub = subs_pts[i]
    u_feeder = np.where(d <= p["feeder_assign_max_dist_m"], ctmt[i], "").astype(object)
    # complaints with a unique coordinate
    dn = pd.read_csv(config.resolve(cfg, paths["complaints"]))
    dn = dn[~dn.duplicated(["lat", "long"], keep=False)]
    x, y = Transformer.from_crs(4326, p["crs_equal_area"], always_xy=True).transform(dn.long.values, dn.lat.values)
    row = np.floor((y - tr.f) / tr.e).astype(np.int64); col = np.floor((x - tr.c) / tr.a).astype(np.int64)
    ok = (row >= 0) & (row < shape[0]) & (col >= 0) & (col < shape[1])
    cnt = pd.Series(row[ok] * shape[1] + col[ok]).value_counts()
    t_cmp = pd.Series(lin).map(cnt).fillna(0).astype(np.int64).to_numpy()
    losses = validation.load_feeder_losses(config.resolve(cfg, paths["feeder_losses"]))
    return dict(ur=ur, uc=uc, lin=lin, tr=tr, shape=shape, patch=patch, u_sub=u_sub, u_feeder=u_feeder,
                t_set=t_set, t_cmp=t_cmp, losses=losses, subs_all=sorted(set(subs_pts)),
                px_km2=res * res / 1e6, complaints_unique=int(len(dn)))


def get_split(cfg: dict, subs_all) -> pd.DataFrame:
    f = cfg["paths"].get("split")
    if f:
        sp = pd.read_csv(config.resolve(cfg, f))
        return sp.rename(columns={"subestacao": "substation", "grupo": "group"}).replace(
            {"calibracao": "calibration", "validacao": "validation"})
    return validation.make_split(subs_all, cfg["seed"])


def evaluate(cfg: dict, cm: dict, patch: np.ndarray, subs: list[str], curves: bool = True) -> dict:
    """Captures, AUC, intervals and the Spearman test for one shadow map."""
    from scipy import stats
    p = cfg["params"]
    budgets = list(p["budgets"])
    i5 = budgets.index(p["main_budget"])
    inset = np.isin(cm["u_sub"], subs)
    res, rows, curve_rows = {"budgets": budgets, "substations": len(subs)}, [], []
    for name, tgt in (("settlements", cm["t_set"]), ("complaints", cm["t_cmp"])):
        pt, fd, tot = validation.unit_tables(patch, cm["u_feeder"], cm["u_sub"], tgt, cm["losses"])
        sc = validation.strategy_curves(pt, fd, tot, pd.Series(1, index=subs), budgets)
        rnd = [validation.random_ci(int(inset.sum()), tgt[inset], b, p["random_draws"], cfg["seed"]) for b in budgets]
        boot = validation.bootstrap(pt, fd, tot, subs, p["main_budget"], p["bootstrap_reps"], cfg["seed"])
        res[name] = {
            "target_total": sc["_totals"][1], "built_up_km2": round(sc["_totals"][0] * cm["px_km2"], 3),
            "capture": {k: [round(float(v), 4) for v in sc[k][0]] for k in ("shadow", "hierarchical", "ntl", "random")},
            "auc": {k: round(float(sc[k][1]), 4) for k in ("shadow", "hierarchical", "ntl", "random")},
            "random_ci95": [[round(m, 4), round(lo, 4), round(hi, 4)] for m, lo, hi in rnd],
            "bootstrap_ci95_main_budget": boot,
        }
        for k in ("shadow", "hierarchical", "ntl"):
            rows.append({"target": name, "strategy": k,
                         **{f"cap{int(round(b * 100))}": round(float(v), 4) for b, v in zip(budgets, sc[k][0])},
                         "auc": round(float(sc[k][1]), 4),
                         "ci_main_lo": boot[k][0], "ci_main_hi": boot[k][1],
                         "random_main_lo": round(rnd[i5][1], 4), "random_main_hi": round(rnd[i5][2], 4)})
        if curves:
            c = validation.curve_xy(pt, fd, tot, subs)
            for k in ("shadow", "hierarchical", "ntl"):
                curve_rows.append(pd.DataFrame({"target": name, "strategy": k, "x": c["x"], "y": c[k]}))
    # Spearman: shadow fraction x NTL% over eligible feeders of the substation set
    df = pd.DataFrame({"feeder": cm["u_feeder"], "sub": cm["u_sub"], "s": patch > 0})
    f = df[(df.feeder != "") & df["sub"].isin(subs)].groupby("feeder").agg(u=("s", "size"), s=("s", "sum"))
    f["frac"] = f.s / f.u
    f = f.join(cm["losses"], how="left")
    e = f[(f.eligible == True) & (f.u * cm["px_km2"] >= p["min_feeder_built_up_km2"])]  # noqa: E712
    r = stats.spearmanr(e.frac, e.ntl_pct)
    res["spearman"] = {"n": int(len(e)), "rho": round(float(r.correlation), 4), "p": float(f"{r.pvalue:.3g}")}
    return res, pd.DataFrame(rows), (pd.concat(curve_rows, ignore_index=True) if curve_rows else None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config/config.yaml")
    ap.add_argument("--group", choices=["validation", "calibration", "all"], default="validation")
    args = ap.parse_args()
    cfg = config.load(args.config)
    out = Path(config.resolve(cfg, cfg["paths"]["results"]))
    out.mkdir(parents=True, exist_ok=True)
    cm = common_inputs(cfg)
    sp = get_split(cfg, cm["subs_all"])
    subs = sp.substation.tolist() if args.group == "all" else sp[sp.group == args.group].substation.tolist()
    res, tab, curves = evaluate(cfg, cm, cm["patch"], subs)
    res["complaints_unique"] = cm["complaints_unique"]
    (out / f"validation_{args.group}.json").write_text(json.dumps(res, indent=2))
    tab.to_csv(out / f"validation_{args.group}.csv", index=False)
    curves.to_csv(out / f"capture_curves_{args.group}.csv", index=False, float_format="%.5f")
    print(tab.to_string(index=False))
    print("Spearman:", res["spearman"])


if __name__ == "__main__":
    main()
