"""ROCLOUD for one storm: images -> cloud polygons -> radii -> metrics.

``run_storm(tracks, cfg)`` follows the main block of ROCLOUD 2.3 for one storm
(``cal_pol``, ``calculo_radios``, ``radio_prom``, ``assym``, ``disp``,
``soli``) and returns the per-fix results and the cloud polygons. Command
line, parallel execution and file formats are added in the next refactor step.
"""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd

from . import metrics
from .mergir import ir_image
from .radii import quadrant_radii
from .segmentation import cloud_polygons

RESULT_COLUMNS = ["r_ne", "r_nw", "r_sw", "r_se", "r_mean",
                  "asymmetry", "dispersion", "solidity", "n_clouds"]


def storm_clouds(tracks: pd.DataFrame, cfg: dict) -> gpd.GeoDataFrame:
    """Cloud polygons of every fix (column ``fix`` = row position in tracks)."""
    frames = []
    for i, fix in enumerate(tracks.itertuples(index=False)):
        clouds = cloud_polygons(ir_image(fix.time, cfg), fix.lon, fix.lat,
                                fix.r_out_km, cfg)
        clouds.insert(0, "fix", i)
        frames.append(clouds)
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True),
                            geometry="geometry", crs="EPSG:4326")


def run_storm(tracks: pd.DataFrame, cfg: dict):
    """Per-fix results (tracks + RESULT_COLUMNS) and the cloud polygons."""
    tracks = tracks.reset_index(drop=True)
    clouds = storm_clouds(tracks, cfg)
    fix = clouds["fix"].to_numpy()
    rows = [quadrant_radii(np.asarray(clouds.geometry)[fix == i], f.lon, f.lat, cfg)
            for i, f in enumerate(tracks.itertuples(index=False))]
    radii = pd.DataFrame(rows, columns=metrics.RADII)
    out = pd.concat([tracks, radii], axis=1)
    out["r_mean"] = metrics.mean_radius(radii)
    out["asymmetry"] = metrics.asymmetry(radii, cfg)
    out["dispersion"] = metrics.dispersion(tracks, radii, clouds, cfg)
    out["solidity"] = metrics.solidity(tracks, radii, clouds, cfg)
    out["n_clouds"] = np.bincount(fix, minlength=len(tracks))
    return out, clouds
