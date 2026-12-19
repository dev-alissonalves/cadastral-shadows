"""Cadastral zone C(x) and cadastral shadow S(x) = U(x) and not C(x).

Cadastral zone used in the paper (the "reproduced map"):
  urban poles (ARE_LOC == 'UB'): buffer of 80 m, union, then erosion of 50 m;
  rural poles (ARE_LOC == 'NU'): buffer of 30 m;
  C = urban part OR rural part, restricted to the utility service area (ARAT).

Rasterisation rule: a grid cell is covered by a point if (a) it contains the
point or (b) its centre is within r metres of the point. This is the GDAL
"cell centre" rasterisation of the buffer, plus the cell that holds the pole,
so that no pole is left uncovered by a grid effect. The erosion is a binary
erosion by a disc (outside the grid counts as not covered), which is the
grid equivalent of buffer(-r) applied to the union of the buffers.
"""
from __future__ import annotations

import glob

import numpy as np
import pandas as pd
import pyogrio
import rasterio
from pyproj import Transformer
from scipy import ndimage

POINT_FIELDS = ["ARE_LOC", "TOTAL", "TOTAL_MT", "CTMT"]


def load_points(pattern: str, crs: str) -> pd.DataFrame:
    """Read one or more point files (GeoPackage from scripts/01 or shapefiles
    with the same fields; a glob pattern is accepted) and project x/y to `crs`."""
    files = sorted(glob.glob(pattern)) or [pattern]
    parts = []
    for f in files:
        df = pyogrio.read_dataframe(f)
        df = df.rename(columns={"TOTAL MT": "TOTAL_MT"})
        tr = Transformer.from_crs(df.crs, crs, always_xy=True)
        x, y = tr.transform(df.geometry.x.to_numpy(), df.geometry.y.to_numpy())
        df = pd.DataFrame(df[[c for c in POINT_FIELDS if c in df.columns]])
        df["x"], df["y"] = x, y
        parts.append(df)
    return pd.concat(parts, ignore_index=True)


def burn_points(shape, transform, x, y, radius) -> tuple[np.ndarray, int]:
    """Mark the cells covered by the points (rule in the module docstring).
    Returns the mask and the number of points outside the grid."""
    radius = np.broadcast_to(np.asarray(radius, dtype="float64"), x.shape)
    res = transform.a
    k = int(np.ceil(radius.max() / res + 0.5))  # neighbourhood whose centres can be <= r away
    col = np.floor((x - transform.c) / res).astype(np.int64)
    row = np.floor((y - transform.f) / transform.e).astype(np.int64)
    h, w = shape
    inside = (row >= 0) & (row < h) & (col >= 0) & (col < w)
    m = np.zeros(shape, dtype=bool)
    m[row[inside], col[inside]] = True  # cell that contains the point
    for dr in range(-k, k + 1):
        for dc in range(-k, k + 1):
            r2, c2 = row + dr, col + dc
            cx = transform.c + (c2 + 0.5) * res
            cy = transform.f + (r2 + 0.5) * transform.e
            ok = ((cx - x) ** 2 + (cy - y) ** 2 <= radius ** 2)
            ok &= (r2 >= 0) & (r2 < h) & (c2 >= 0) & (c2 < w)
            m[r2[ok], c2[ok]] = True
    return m, int((~inside).sum())


def disk_offsets(radius_m: float, res: float):
    """Offsets (dr, dc) of a disc of radius `radius_m` (centre to centre)."""
    k = int(np.floor(radius_m / res))
    return [(dr, dc) for dr in range(-k, k + 1) for dc in range(-k, k + 1)
            if (dr * res) ** 2 + (dc * res) ** 2 <= radius_m ** 2 + 1e-9]


def erode_disk(mask: np.ndarray, radius_m: float, res: float) -> np.ndarray:
    """Binary erosion by a disc (outside the grid counts as not covered)."""
    out = mask.copy()
    h, w = mask.shape
    for dr, dc in disk_offsets(radius_m, res):
        if dr == 0 and dc == 0:
            continue
        rs, re_ = max(0, -dr), min(h, h - dr)
        cs, ce = max(0, -dc), min(w, w - dc)
        out[rs:re_, cs:ce] &= mask[rs + dr:re_ + dr, cs + dc:ce + dc]
        if dr > 0: out[h - dr:, :] = False
        if dr < 0: out[:-dr, :] = False
        if dc > 0: out[:, w - dc:] = False
        if dc < 0: out[:, :-dc] = False
    return out


def closing_px(size_m: float, res: float) -> int:
    """Size (odd, in cells) of a square structuring element of `size_m` metres."""
    n = max(1, int(round(size_m / res)))
    return n if n % 2 else n + 1


def closing(mask: np.ndarray, size_px: int) -> np.ndarray:
    """Morphological closing with a square element, done separably (rows, then
    columns), which equals the square element and is much faster on large grids."""
    if size_px <= 1:
        return mask
    p = size_px
    a = np.pad(mask, p, constant_values=False)
    row, col = np.ones((1, p), bool), np.ones((p, 1), bool)
    a = ndimage.binary_dilation(ndimage.binary_dilation(a, row), col)
    a = ndimage.binary_erosion(ndimage.binary_erosion(a, row, border_value=1), col, border_value=1)
    return a[p:-p, p:-p]


def service_area_mask(shape, transform, gdb: str, crs: str, layer: str = "ARAT") -> np.ndarray:
    """Utility service area (BDGD layer ARAT) rasterised by cell centre."""
    import geopandas as gpd
    from rasterio.features import rasterize
    g = gpd.read_file(gdb, layer=layer).to_crs(crs)
    g = g[g.geometry.notna()]
    return rasterize(((geom, 1) for geom in g.make_valid()), out_shape=shape, transform=transform,
                     fill=0, dtype="uint8").astype(bool)


def cadastral_zone(shape, transform, pts: pd.DataFrame, urban_buffer_m: float = 80,
                   urban_erosion_m: float = 50, rural_buffer_m: float = 30) -> np.ndarray:
    """Cadastral zone C of the paper (see the module docstring)."""
    res = transform.a
    ub = (pts["ARE_LOC"] == "UB").to_numpy()
    nu = (pts["ARE_LOC"] == "NU").to_numpy()
    x, y = pts.x.to_numpy(), pts.y.to_numpy()
    c_ub, _ = burn_points(shape, transform, x[ub], y[ub], urban_buffer_m)
    c_ub = erode_disk(c_ub, urban_erosion_m, res)
    c_nu, _ = burn_points(shape, transform, x[nu], y[nu], rural_buffer_m)
    return c_ub | c_nu


def write_mask(mask: np.ndarray, valid: np.ndarray, ref_tif, dst) -> None:
    with rasterio.open(ref_tif) as ref:
        prof = ref.profile.copy()
    prof.update(dtype="uint8", nodata=255, compress="deflate", tiled=True,
                blockxsize=512, blockysize=512, BIGTIFF="IF_SAFER")
    out = np.where(valid, mask.astype("uint8"), 255).astype("uint8")
    with rasterio.open(dst, "w", **prof) as f:
        f.write(out, 1)
