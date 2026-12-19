#!/usr/bin/env python3
"""Appendix A: medium-voltage (MV) customers as false positives of the map.

The cadastral zone uses poles with customers; large MV customers (industries,
warehouses) can sit on lots far from those poles and show up as shadow.
MV connection points come from the public BDGD (UCMT_tab joined to PONNOT).
Variants of S, each evaluated at the main budget on the validation half:
  A_d: remove from S the cells within d metres of an MV connection point;
  B_d: remove every shadow patch that has an MV connection point within d metres.
Needs the same non-distributed utility data as scripts/03.

Usage: python scripts/04_sensitivity_mv.py --config config/config.yaml
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from cadastral_shadows import config, coverage, validation  # noqa: E402

_spec = importlib.util.spec_from_file_location("val03", HERE / "03_validation.py")
val03 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(val03)


def mv_points(gdb: str, crs: str) -> pd.DataFrame:
    import pyogrio
    from pyproj import Transformer
    uc = pyogrio.read_dataframe(gdb, layer="UCMT_tab", columns=["PN_CON"], read_geometry=False)
    pn = pyogrio.read_dataframe(gdb, layer="PONNOT", columns=["COD_ID"])
    tr = Transformer.from_crs(pn.crs, crs, always_xy=True)
    pn["x"], pn["y"] = tr.transform(pn.geometry.x.to_numpy(), pn.geometry.y.to_numpy())
    m = uc.merge(pd.DataFrame(pn.drop(columns="geometry")), left_on="PN_CON", right_on="COD_ID", how="left")
    return m[m.x.notna()].drop_duplicates(["x", "y"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config/config.yaml")
    args = ap.parse_args()
    cfg = config.load(args.config)
    p, paths = cfg["params"], cfg["paths"]
    cm = val03.common_inputs(cfg)
    sp = val03.get_split(cfg, cm["subs_all"])
    val = sp[sp.group == "validation"].substation.tolist()
    # Everything works on the built-up cells only (no grid-sized arrays).
    # "Within d of an MV point" uses the cell centre; for d >= the cell size this
    # equals the rasterisation rule of coverage.burn_points.
    from scipy.spatial import cKDTree
    ur, uc, lin = cm["ur"], cm["uc"], cm["lin"]
    patch0 = cm["patch"]
    tr, width = cm["tr"], cm["shape"][1]
    mv = mv_points(config.resolve(cfg, paths["bdgd"]), p["crs_equal_area"])
    dist, _ = cKDTree(np.column_stack([mv.x.to_numpy(), mv.y.to_numpy()])).query(
        np.column_stack([tr.c + (uc + 0.5) * tr.a, tr.f + (ur + 0.5) * tr.e]), k=1, workers=-1)
    px_km2 = cm["px_km2"]
    w = pd.Series(1, index=val)

    out = Path(config.resolve(cfg, paths["results"]))
    out.mkdir(parents=True, exist_ok=True)
    ckpt = out / "sensitivity_mv.partial.csv"     # one row per finished variant; resumed if present
    done = pd.read_csv(ckpt).to_dict("records") if ckpt.exists() else []
    rows = list(done)

    def finished(variant, d):
        return any(r["variant"] == variant and r["radius_m"] == d for r in done)

    def save(r):
        rows.append(r)
        pd.DataFrame(rows).to_csv(ckpt, index=False)

    def assess(patch, variant, d):
        row = {"variant": variant, "radius_m": d, "shadow_km2": round(float((patch > 0).sum()) * px_km2, 1)}
        for name, tgt in (("settlements", cm["t_set"]), ("complaints", cm["t_cmp"])):
            pt, fd, tot = validation.unit_tables(patch, cm["u_feeder"], cm["u_sub"], tgt, cm["losses"])
            sc = validation.strategy_curves(pt, fd, tot, w, [p["main_budget"]])
            row[f"cap_{name}_shadow"] = round(float(sc["shadow"][0][0]) * 100, 1)
            row[f"cap_{name}_ntl"] = round(float(sc["ntl"][0][0]) * 100, 1)
        print(row, flush=True)
        return row

    if not finished("reference", 0):
        save(assess(patch0, "reference", 0))
    for d in p["mv_radii_m"]:
        if d < tr.a:
            raise SystemExit("mv_radii_m must be at least the cell size")
        near = dist <= d
        if finished("A_remove_disc", d) and finished("B_remove_patch", d):
            continue
        keep = (patch0 > 0) & ~near
        patch_a = np.zeros_like(patch0)
        patch_a[keep] = validation.label_cells(lin[keep], width)
        r = assess(patch_a, "A_remove_disc", d)
        r["removed_km2"] = round(float(((patch0 > 0) & near).sum()) * px_km2, 1); save(r)
        # B_d: whole patches touched by the disc are removed; the others keep their labels
        hit = np.unique(patch0[near & (patch0 > 0)])
        patch_b = np.where(np.isin(patch0, hit), 0, patch0)
        r = assess(patch_b, "B_remove_patch", d)
        r["removed_km2"] = round(float(((patch0 > 0) & (patch_b == 0)).sum()) * px_km2, 1)
        r["patches_removed"] = int(len(hit)); save(r)
    pd.DataFrame(rows).to_csv(out / "sensitivity_mv.csv", index=False)
    ckpt.unlink()
    (out / "sensitivity_mv_info.json").write_text(json.dumps({"mv_points_unique": int(len(mv))}, indent=1))


if __name__ == "__main__":
    main()
