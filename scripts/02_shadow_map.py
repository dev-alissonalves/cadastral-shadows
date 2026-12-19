#!/usr/bin/env python3
"""Cadastral shadow map S = U and not C inside the utility service area.

Outputs (in paths.outputs): boundary.gpkg, landcover_<res>m.tif,
built_up_<res>m.tif (U), shadow_<res>m.tif (S; 255 outside the service area)
and shadow_map_summary.json.
A full state-wide run at 10 m needs tens of GB of RAM; set params.bbox for a
short test on a small window.

Usage: python scripts/02_shadow_map.py --config config/config.yaml
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import rasterio

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cadastral_shadows import config, coverage, occupation  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config/config.yaml")
    ap.add_argument("--force", action="store_true", help="redo the land-cover warp even if its output exists")
    args = ap.parse_args()
    cfg = config.load(args.config)
    p, paths = cfg["params"], cfg["paths"]
    res, crs = p["grid_resolution_m"], p["crs_equal_area"]
    out = Path(config.resolve(cfg, paths["outputs"]))
    out.mkdir(parents=True, exist_ok=True)

    boundary = out / "boundary.gpkg"
    classes = out / f"landcover_{res}m.tif"
    u_tif = out / f"built_up_{res}m.tif"
    s_tif = out / f"shadow_{res}m.tif"
    info = occupation.prepare_boundary(config.resolve(cfg, paths["boundary"]), boundary, crs, p.get("bbox"))
    if args.force or not classes.exists():  # the warp is the slow part of a state-wide run
        occupation.warp_landcover(config.resolve(cfg, paths["mapbiomas"]), boundary, classes, crs, res)
    occupation.binary_mask(classes, u_tif, p["urban_class"])

    with rasterio.open(u_tif) as f:
        u = f.read(1); tr = f.transform; shape = f.shape
    service = coverage.service_area_mask(shape, tr, config.resolve(cfg, paths["bdgd"]), crs)
    valid = (u != 255) & service
    pts = coverage.load_points(config.resolve(cfg, paths["poles"]), crs)
    pts = pts[pts["TOTAL"].fillna(0) + pts.get("TOTAL_MT", 0) >= p["min_customers"]]
    c = coverage.cadastral_zone(shape, tr, pts, p["urban_buffer_m"], p["urban_erosion_m"], p["rural_buffer_m"])
    occ = (u == 1) & valid
    s = occ & ~c
    del c
    coverage.write_mask(s, valid, u_tif, s_tif)
    px_km2 = res * res / 1e6
    info.update({
        "grid_resolution_m": res, "bbox": p.get("bbox"),
        "built_up_in_service_area_km2": round(float(occ.sum()) * px_km2, 3),
        "shadow_km2": round(float(s.sum()) * px_km2, 3),
        "shadow_fraction": round(float(s.sum()) / max(float(occ.sum()), 1.0), 6),
        "poles_urban_UB": int((pts.ARE_LOC == "UB").sum()), "poles_rural_NU": int((pts.ARE_LOC == "NU").sum()),
        "outputs": {"built_up": u_tif.name, "shadow": s_tif.name},
    })
    (out / "shadow_map_summary.json").write_text(json.dumps(info, indent=2))
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
