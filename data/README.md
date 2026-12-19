# Data

Nothing under `data/` is versioned (see `.gitignore`). Suggested layout:

```
data/public/        downloaded public data (scripts/00 and MapBiomas)
data/derived/       poles_with_customers.gpkg (scripts/01)
data/confidential/  utility data, never shared (scripts/03 and 04)
```

## Public data

| Data | Source | How to get it |
|---|---|---|
| BDGD of CEMIG-D, reference date 2023-12-31, version V11 (layers ARAT, PONNOT, UCBT_tab, UCMT_tab) | ANEEL open data portal (ArcGIS item `52904205104349d19142c5892ec50844`), File Geodatabase, 4.49 GB | `scripts/00` (SHA-256 checked). It is read straight from the zip. |
| State boundary of Minas Gerais, 2023 | IBGE, Malha Municipal Digital 2023 (`MG_UF_2023.zip`) | `scripts/00` |
| MapBiomas Land Cover 10 m, Collection 4 (Sentinel-2), year 2023 | MapBiomas Brasil, <https://brasil.mapbiomas.org> | Export the 2023 coverage for Minas Gerais from the MapBiomas platform (or Google Earth Engine) as GeoTIFF, then save it as `data/public/mapbiomas_10m_2023.tif`. Urban class = 24. |

Notes

- Other years or utilities work the same way: any BDGD has the same layers.
- The poles in `data/derived/poles_with_customers.gpkg` come only from public
  data (`PONNOT` joined to `UCBT_tab` and `UCMT_tab` through `PN_CON`).

## Utility data (not distributed)

The validation in the paper used data that the utility (CEMIG) provided under
a confidentiality agreement. To run `scripts/03` and `04` with other data,
supply files in these formats:

| Configuration key | Format | Columns |
|---|---|---|
| `settlements` | any vector format read by GeoPandas (polygons, any CRS) | geometry only |
| `complaints` | CSV, WGS84 | `lat`, `long` (one row per substantiated complaint) |
| `feeder_losses` | CSV | `feeder` (same code as `CTMT` in the BDGD), `ntl_pct` (NTL as a fraction of injected energy, e.g. 0.12), `eligible` (1/0) |
| `split` (optional) | CSV | `substation`, `group` (`calibration` / `validation`); if absent, it is drawn with the configured seed |

In the paper, a feeder was eligible when its energy balance was usable:
consumption and measured energy above zero, an NTL estimate above zero and
below 50%, a feeder of normal type and flagged for loss calculation by the
utility.
