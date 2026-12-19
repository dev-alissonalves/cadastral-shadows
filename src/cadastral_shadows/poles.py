"""Poles with registered customers, rebuilt from the public BDGD (ANEEL).

The BDGD (Base de Dados Geográfica da Distribuidora) is published by ANEEL for
every Brazilian distribution utility. Each low-voltage (UCBT_tab) and
medium-voltage (UCMT_tab) consumer unit points to its connection point
(PN_CON), which is a feature of the PONNOT layer (COD_ID). A pole "has
registered customers" when at least one consumer unit of any status points to
it. Consumer units are counted once each (distinct COD_ID): the consumer
tables repeat some units in more than one row. The feeder of a pole (CTMT) is
the most frequent feeder among its low-voltage units, or among its
medium-voltage units when it has none. High-voltage units (UCAT_tab) are not
used.
"""
from __future__ import annotations

import geopandas as gpd
import pandas as pd
import pyogrio

OUT_COLUMNS = ["COD_ID", "TIP_PN", "ARE_LOC", "TOTAL", "TOTAL_MT", "CTMT", "geometry"]


def _mode_by_point(df: pd.DataFrame) -> pd.Series:
    """Most frequent CTMT per PN_CON (ties broken by the smallest code)."""
    c = df.groupby(["PN_CON", "CTMT"]).size().reset_index(name="n")
    c = c.sort_values(["PN_CON", "n", "CTMT"], ascending=[True, False, True]).drop_duplicates("PN_CON")
    return c.set_index("PN_CON")["CTMT"]


def poles_with_customers(gdb: str, min_customers: int = 1) -> gpd.GeoDataFrame:
    """Read PONNOT, UCBT_tab and UCMT_tab from a BDGD File Geodatabase (it can be
    read straight from the zip with a /vsizip/ path) and return the poles with at
    least `min_customers` consumer units, in the BDGD coordinate system."""
    pn = pyogrio.read_dataframe(gdb, layer="PONNOT", columns=["COD_ID", "TIP_PN", "ARE_LOC"])
    cols = ["COD_ID", "PN_CON", "CTMT"]
    lv = pyogrio.read_dataframe(gdb, layer="UCBT_tab", columns=cols, read_geometry=False).drop_duplicates("COD_ID")
    mv = pyogrio.read_dataframe(gdb, layer="UCMT_tab", columns=cols, read_geometry=False).drop_duplicates("COD_ID")
    n_lv = lv.groupby("PN_CON").size()
    n_mv = mv.groupby("PN_CON").size()
    feeder = _mode_by_point(lv)
    feeder = feeder.combine_first(_mode_by_point(mv))
    pn["TOTAL"] = pn.COD_ID.map(n_lv).fillna(0).astype("int64")
    pn["TOTAL_MT"] = pn.COD_ID.map(n_mv).fillna(0).astype("int64")
    pn["CTMT"] = pn.COD_ID.map(feeder).fillna("").astype(str)
    out = pn[(pn.TOTAL + pn.TOTAL_MT) >= min_customers]
    return out[OUT_COLUMNS].reset_index(drop=True)
