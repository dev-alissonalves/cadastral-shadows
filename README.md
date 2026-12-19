# cadastral-shadows

Code for the paper *Feeder Non-Technical Losses and Cadastral-Shadow
Susceptibility for Locating Informal Settlements: A Statewide Validation
Against a Utility Cadastre* (submitted to *Electric Power Systems Research*).

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25430682.svg)](https://doi.org/10.5281/zenodo.25430682)

Archived on Zenodo: all versions [10.5281/zenodo.25430682](https://doi.org/10.5281/zenodo.25430682);
v1.0.0 [10.5281/zenodo.25430683](https://doi.org/10.5281/zenodo.25430683).
<!-- TODO: add the DOI of the paper after publication. -->

A **cadastral shadow** is built-up land that lies outside the registered
distribution network. The code:

1. maps built-up land `U` from MapBiomas (10 m, urban class);
2. builds a cadastral zone `C` from the poles that have registered customers in
   the utility's regulatory geographic database (BDGD, published by ANEEL);
3. computes the shadow `S = U AND NOT C` inside the utility service area;
4. compares two inspection guides, the shadow map and the ranking of
   feeders by non-technical losses (NTL%). Both are scored with capture
   curves against utility records, in a pre-registered design with held-out
   substations.

## What can be reproduced with public data only

| Step | Script | Data | Public? |
|---|---|---|---|
| 0 | `scripts/00_download_public_data.py` | BDGD CEMIG-D 2023 (ANEEL), IBGE boundary; MapBiomas by hand | yes |
| 1 | `scripts/01_poles_with_customers.py` | BDGD | yes |
| 2 | `scripts/02_shadow_map.py` | MapBiomas 10 m, BDGD, boundary | yes |
| 3 | `scripts/03_validation.py` | + settlements, complaints, feeder losses | **no** (utility data) |
| 4 | `scripts/04_sensitivity_mv.py` | as step 3 (Appendix A) | **no** (utility data) |
| 5 | `scripts/05_figures.py` | aggregated results in `results/` | yes |

The utility data used in steps 3 and 4 (informal-settlement cadastre,
substantiated complaints and feeder energy balance) were provided by the
utility under a confidentiality agreement and are **not distributed**.
`data/README.md` describes the format each script expects, so the validation
can be run with another utility's data. The aggregated results of the paper
are in `results/` and are enough to redraw the figures.

## Installation

Python 3.11 or later and GDAL (`gdalwarp`) on the PATH.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt   # exact versions used in the paper
.venv/bin/pip install -e .                  # optional: install the package
```

## Running

```bash
cp config/config.example.yaml config/config.yaml   # edit the paths if needed
python scripts/00_download_public_data.py
python scripts/01_poles_with_customers.py
python scripts/02_shadow_map.py
python scripts/03_validation.py        # needs utility data
python scripts/04_sensitivity_mv.py    # needs utility data
python scripts/05_figures.py
```

A state-wide run at 10 m covers a grid of about 118,500 × 96,300 cells and
needs tens of GB of RAM (the paper used a 256 GB workstation). For a quick test, set `params.bbox` in the
configuration, as longitude/latitude in EPSG:4674. For example, use
`[-44.05, -19.95, -43.85, -19.80]` for a window over Belo Horizonte.

Tests on synthetic data: `python -m pytest tests` (or `python tests/test_core.py`).

## Method parameters (as in the paper)

- Grid: SIRGAS 2000 / Brazil Albers (EPSG:10857), 10 m.
- Built-up land: MapBiomas class 24.
- Poles with registered customers: a PONNOT feature with at least one LV or MV
  consumer unit pointing to it (`PN_CON`).
- Cadastral zone: urban poles get an 80 m buffer, the union is eroded by 50 m;
  rural poles get a 30 m buffer.
- Feeder of a built-up cell: the feeder of the nearest pole within 250 m.
  Substation: the nearest pole, with no distance limit.
- Validation: substations split in halves with seed 42. Budgets are 1, 5 and
  10% of built-up area, with 5% as the main budget. The random baseline uses
  1,000 draws; the bootstrap uses 1,000 resamples by substation.

## License and citation

Code: MIT (see `LICENSE`). If you use this code, please cite the paper and this
software (`CITATION.cff`).

Input data keep their own licences and are not redistributed here. The BDGD
is published by ANEEL under the ODbL (see `docs/bdgd-to-processed-ponnot.md`),
so attribute it, and release any BDGD-derived database you share under the
ODbL. Follow the MapBiomas and IBGE terms of use for their products.

## Funding

This work was supported by Companhia Energética de Minas Gerais (CEMIG) under
the Research and Development Programme regulated by ANEEL (grant number
PD-04950-D0664) and by CAPES (Finance Code 001).

## Contents of `results/`

Aggregated results of the paper (validation half, 192 substations), produced
by `scripts/03_validation.py` and used by `scripts/05_figures.py`:
`validation_validation.csv` and `.json` (captures at 1, 5 and 10% of built-up
area, AUC, bootstrap and random intervals, Spearman test) and
`capture_curves_validation.csv`. Running steps 01 to 03 with the public poles
gives the same captures; see `docs/bdgd-to-processed-ponnot.md`.
