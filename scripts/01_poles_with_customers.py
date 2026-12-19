#!/usr/bin/env python3
"""Poles with registered customers from the public BDGD (see cadastral_shadows.poles).

Usage: python scripts/01_poles_with_customers.py --config config/config.yaml
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cadastral_shadows import config, poles  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config/config.yaml")
    args = ap.parse_args()
    cfg = config.load(args.config)
    gdb = config.resolve(cfg, cfg["paths"]["bdgd"])
    out = Path(config.resolve(cfg, cfg["paths"]["poles"]))
    out.parent.mkdir(parents=True, exist_ok=True)
    g = poles.poles_with_customers(gdb, cfg["params"]["min_customers"])
    g.to_file(out, driver="GPKG", layer="poles")
    info = {"poles": int(len(g)), "urban_UB": int((g.ARE_LOC == "UB").sum()),
            "rural_NU": int((g.ARE_LOC == "NU").sum()), "with_mv_customers": int((g.TOTAL_MT > 0).sum()),
            "lv_customers": int(g.TOTAL.sum()), "mv_customers": int(g.TOTAL_MT.sum()), "file": str(out)}
    print(json.dumps(info, indent=1))


if __name__ == "__main__":
    main()
