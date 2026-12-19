#!/usr/bin/env python3
"""Figures from the aggregated results (no utility data needed).

- capture curves on the validation half (paper, capture-curve figure);
- graphical abstract (captures at the main budget).
Reads paths.results (the files in results/ reproduce the paper) and writes
PDF and PNG (300 dpi) to paths.results/figures.

Usage: python scripts/05_figures.py --config config/config.yaml
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cadastral_shadows import PLOT_STYLE, config  # noqa: E402

COLORS = {"shadow": "#0072B2", "ntl": "#D55E00", "hierarchical": "#7f7f7f"}
LABELS = {"shadow": "Shadow map, largest patches first", "ntl": "Feeder NTL% ranking",
          "hierarchical": "Hierarchical (NTL% feeder, then patches)"}


def fig_capture(res: Path, figs: Path) -> None:
    df = pd.read_csv(res / "capture_curves_validation.csv")
    fig, axs = plt.subplots(1, 2, figsize=(7.16, 3.9), sharey=True)
    for ax, target, title in ((axs[0], "settlements", "(a) Utility informal-settlement cadastre"),
                              (axs[1], "complaints", "(b) Unique-coordinate substantiated complaints")):
        g = df[df.target == target]
        for k in ("shadow", "ntl", "hierarchical"):
            d = g[g.strategy == k]
            ax.plot(d.x * 100, d.y * 100, color=COLORS[k], lw=1.8 if k != "hierarchical" else 1.3,
                    ls="-" if k != "hierarchical" else "-.", label=LABELS[k])
        ax.plot([0, 100], [0, 100], color="k", lw=0.8, ls=":", label="Random (expected)")
        ax.axvline(5, color="0.6", lw=0.6)
        ax.set_xlim(0, 30); ax.set_ylim(0, 80)
        ax.set_xlabel("Built-up area inspected (%)", fontsize=9)
        ax.set_title(title, fontsize=9)
    axs[0].set_ylabel("Target captured (%)", fontsize=9)
    h, l = axs[0].get_legend_handles_labels()
    fig.legend(h, l, fontsize=8, loc="lower center", ncol=2, frameon=False, bbox_to_anchor=(0.5, 0.0))
    fig.tight_layout(rect=(0, 0.13, 1, 1))
    for ext, kw in (("pdf", {}), ("png", {"dpi": 300})):
        fig.savefig(figs / f"fig_capture.{ext}", **kw)
    plt.close(fig)


def graphical_abstract(res: Path, figs: Path) -> None:
    t = pd.read_csv(res / "validation_validation.csv").set_index(["target", "strategy"])
    cap = {k: 100 * float(t.loc[k, "cap5"]) for k in t.index}
    ntl_a, sh_a = cap[("settlements", "ntl")], cap[("settlements", "shadow")]
    ntl_c, sh_c = cap[("complaints", "ntl")], cap[("complaints", "shadow")]
    plt.rcParams.update({"font.family": "serif", "font.size": 9})
    fig = plt.figure(figsize=(2656 / 300, 1062 / 300), dpi=300)
    ax = fig.add_axes([0, 0, 0.62, 1]); ax.set_xlim(0, 10); ax.set_ylim(0, 4); ax.axis("off")

    def box(x, y, w, h, txt, ec, fc="white"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.04,rounding_size=0.12", ec=ec, fc=fc, lw=1.2))
        ax.text(x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=8)

    def arrow(x0, y0, x1, y1):
        ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=10, lw=1, color="0.25"))

    box(0.2, 2.45, 2.7, 1.25, "Built-up land $U$\n(MapBiomas 10 m)", "0.3")
    box(0.2, 0.30, 2.7, 1.25, "Poles with registered\ncustomers (BDGD)\n$\\rightarrow$ cadastral zone $C$", "0.3")
    box(3.7, 2.45, 2.9, 1.25, "Cadastral shadow\n$S = U \\wedge \\neg C$", "#FF1E1E", "#FFE5E5")
    box(3.7, 0.30, 2.9, 1.25, "Feeder NTL ranking\n(energy balance)", "#D55E00", "#FBE6D6")
    box(7.3, 1.0, 2.5, 2.0, "Validation against the\nutility's cadastre of\ninformal settlements\nand complaints\n(held-out substations)", "0.3")
    arrow(2.95, 3.07, 3.65, 3.07); arrow(2.95, 0.92, 3.65, 2.7)
    arrow(6.65, 3.07, 7.25, 2.4); arrow(6.65, 0.92, 7.25, 1.6)
    bx = fig.add_axes([0.70, 0.20, 0.28, 0.62])
    x = np.arange(2); w = 0.26
    bx.bar(x - w, [ntl_a, ntl_c], w, color=COLORS["ntl"], label="Feeder NTL")
    bx.bar(x, [sh_a, sh_c], w, color=COLORS["shadow"], label="Shadow map")
    bx.bar(x + w, [5, 5], w, color="0.7", label="Random")
    for xi, v in zip(list(x - w) + list(x) + list(x + w), [ntl_a, ntl_c, sh_a, sh_c, 5, 5]):
        bx.text(xi, v + 1, f"{v:.0f}" if v >= 1 else f"{v:.1f}", ha="center", fontsize=7)
    bx.set_xticks(x, ["Settlement\narea", "Complaints"], fontsize=8)
    bx.set_ylabel("Captured at 5% of\nbuilt-up area (%)", fontsize=8)
    bx.set_ylim(0, 50); bx.spines[["top", "right"]].set_visible(False)
    bx.legend(fontsize=7, frameon=False, loc="upper right")
    for ext in ("pdf", "png"):
        fig.savefig(figs / f"graphical_abstract.{ext}", dpi=300)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config/config.yaml")
    args = ap.parse_args()
    cfg = config.load(args.config)
    res = Path(config.resolve(cfg, cfg["paths"]["results"]))
    figs = res / "figures"
    figs.mkdir(parents=True, exist_ok=True)
    plt.style.use(PLOT_STYLE)
    fig_capture(res, figs)
    graphical_abstract(res, figs)
    print(f"figures in {figs}")


if __name__ == "__main__":
    main()
