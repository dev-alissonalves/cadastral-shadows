"""Built-up land U(x): the urban class of MapBiomas on a common equal-area grid.

Steps
  1. prepare_boundary: dissolve the study boundary, project it, optionally clip
     it to a bounding box (for short test runs);
  2. warp_landcover: clip MapBiomas by the boundary and resample it onto the
     grid (nearest neighbour, aligned to multiples of the resolution) with gdalwarp;
  3. binary_mask: U = 1 where class == urban, 0 on the other valid classes,
     255 outside the study boundary or where there is no data.
The source raster is only read.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio

NODATA_OUT = 255


def prepare_boundary(src: str, dst: Path, crs: str, bbox=None, bbox_crs: str = "EPSG:4674") -> dict:
    """Dissolve the boundary, project it to `crs` and write it as GeoPackage
    (layer 'boundary'). `bbox` = (xmin, ymin, xmax, ymax) in `bbox_crs` clips it."""
    g = gpd.read_file(src).dissolve()
    if bbox is not None:
        from shapely.geometry import box
        clip = gpd.GeoDataFrame(geometry=[box(*bbox)], crs=bbox_crs).to_crs(g.crs)
        g = gpd.overlay(g, clip, how="intersection")
    g = g.to_crs(crs)
    dst.parent.mkdir(parents=True, exist_ok=True)
    g[["geometry"]].to_file(dst, driver="GPKG", layer="boundary")
    return {"boundary_area_km2": float(g.area.sum() / 1e6)}


def warp_landcover(src: str, cutline: Path, dst: Path, crs: str, res: float) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "gdalwarp", "-overwrite",
        "-t_srs", crs, "-tr", str(res), str(res), "-tap",
        "-r", "near",
        "-cutline", str(cutline), "-cl", "boundary", "-crop_to_cutline",
        "-srcnodata", "0", "-dstnodata", "0",
        "-multi", "-wo", "NUM_THREADS=ALL_CPUS", "-wm", "4096",
        "-co", "COMPRESS=DEFLATE", "-co", "PREDICTOR=2", "-co", "TILED=YES",
        "-co", "BIGTIFF=IF_SAFER",
        str(src), str(dst),
    ]
    subprocess.run(cmd, check=True)


def binary_mask(classes_tif: Path, dst: Path, urban_class: int) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(classes_tif) as src:
        prof = src.profile.copy()
        prof.update(dtype="uint8", nodata=NODATA_OUT, compress="deflate", tiled=True,
                    blockxsize=512, blockysize=512, BIGTIFF="IF_SAFER")
        with rasterio.open(dst, "w", **prof) as out:
            for _, win in src.block_windows(1):
                a = src.read(1, window=win)
                u = np.full(a.shape, NODATA_OUT, dtype="uint8")
                valid = a != 0
                u[valid] = (a[valid] == urban_class).astype("uint8")
                out.write(u, 1, window=win)
