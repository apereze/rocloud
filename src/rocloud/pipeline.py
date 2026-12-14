"""ROCLOUD for one storm: images -> cloud polygons -> radii -> metrics.

``run_storm(tracks, cfg, workers)`` follows the main block of ROCLOUD 2.3 for
one storm (``cal_pol``, ``calculo_radios``, ``radio_prom``, ``assym``, ``disp``,
``soli``) and returns the per-fix results and the cloud polygons.

Fixes are independent until the metrics, so their images and polygons are
processed by a pool of ``workers`` processes. A fix that fails (missing image,
geometry error) is logged and kept with its error message in the ``error``
column and no radii; 2.3 stopped, and the 2025 notebook silently skipped the
whole storm.
"""

from __future__ import annotations

import logging
from concurrent.futures import ProcessPoolExecutor

import geopandas as gpd
import numpy as np
import pandas as pd

from . import imerg, metrics, rpb
from .mergir import ir_image
from .radii import quadrant_radii
from .segmentation import cloud_polygons, empty_clouds
from .wind_profile import apply_outer_radius

log = logging.getLogger(__name__)

RESULT_COLUMNS = ["r_ne", "r_nw", "r_sw", "r_se", "r_mean",
                  "asymmetry", "dispersion", "solidity", "n_clouds",
                  "n_edge_clouds", "n_quadrants", "radius_source", "error",
                  "rpb_ne", "rpb_nw", "rpb_sw", "rpb_se", "rpb_mean", "rpb_error"]


def _fix_clouds(job):
    """Cloud polygons of one fix; never raises (worker function)."""
    i, time, lon, lat, r_out_km, cfg = job
    try:
        window = cfg["ir"].get("domain", "crop") == "window"
        if window and (lat > cfg["quadrants"]["max_fix_lat_deg"]
                       or not np.isfinite(r_out_km)):
            clouds = empty_clouds()          # no radii: do not read the image
        else:
            clouds = cloud_polygons(ir_image(time, cfg, lon, lat, r_out_km),
                                    lon, lat, r_out_km, cfg)
        error = ""
    except Exception as exc:  # recorded per fix, the storm goes on
        clouds, error = empty_clouds(), f"{type(exc).__name__}: {exc}"
        log.error("fix %d (%s): %s", i, time, error)
    clouds.insert(0, "fix", i)
    return clouds, error


def _fix_rpb(job):
    """RPB of one fix; never raises (worker function)."""
    t, lon, lat, r_out_km, radii, r_mean, cfg = job
    try:
        rain, _, grid_lat, grid_lon = imerg.rain_mask(t, lon, lat, r_out_km, cfg)
        return rpb.rpb_radii(rain, grid_lat, grid_lon, lon, lat, radii, r_mean,
                             cfg), ""
    except Exception as exc:  # recorded per fix
        error = f"{type(exc).__name__}: {exc}"
        log.error("RPB %s: %s", t, error)
        return np.full(5, np.nan), error


def storm_rpb(out: pd.DataFrame, cfg: dict, workers: int = 1):
    """RPB columns of every fix with ROCLOUD radii and IMERG coverage."""
    values = np.full((len(out), 5), np.nan)
    errors = [""] * len(out)
    radii = out[metrics.RADII].to_numpy(dtype=np.float64)
    jobs, rows = [], []
    for i, f in enumerate(out.itertuples(index=False)):
        if np.isfinite(radii[i]).all() and imerg.available(f.time, cfg):
            jobs.append((f.time, f.lon, f.lat, f.r_out_km, radii[i], f.r_mean, cfg))
            rows.append(i)
    if workers > 1 and len(jobs) > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            done = list(pool.map(_fix_rpb, jobs))
    else:
        done = [_fix_rpb(job) for job in jobs]
    for i, (v, e) in zip(rows, done, strict=True):
        values[i], errors[i] = v, e
    return values, errors


def storm_clouds(tracks: pd.DataFrame, cfg: dict, workers: int = 1):
    """Cloud polygons of every fix (``fix`` = row position) and per-fix errors."""
    jobs = [(i, f.time, f.lon, f.lat, f.r_out_km, cfg)
            for i, f in enumerate(tracks.itertuples(index=False))]
    if workers > 1 and len(jobs) > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            done = list(pool.map(_fix_clouds, jobs))
    else:
        done = [_fix_clouds(job) for job in jobs]
    clouds = gpd.GeoDataFrame(pd.concat([c for c, _ in done], ignore_index=True),
                              geometry="geometry", crs="EPSG:4326")
    return clouds, [e for _, e in done]


def run_storm(tracks: pd.DataFrame, cfg: dict, workers: int = 1):
    """Per-fix results (tracks + RESULT_COLUMNS) and the cloud polygons."""
    tracks = apply_outer_radius(tracks.reset_index(drop=True), cfg)
    clouds, errors = storm_clouds(tracks, cfg, workers)
    fix = clouds["fix"].to_numpy(dtype=int)
    geoms = np.asarray(clouds.geometry, dtype=object)
    rows = [quadrant_radii(geoms[fix == i], f.lon, f.lat, cfg)
            for i, f in enumerate(tracks.itertuples(index=False))]
    radii = pd.DataFrame(rows, columns=metrics.RADII)
    radii, n_quadrants, source = metrics.fill_missing_quadrants(radii, tracks,
                                                                errors, cfg)
    out = pd.concat([tracks, radii], axis=1)
    out["r_mean"] = metrics.mean_radius(radii)
    out["asymmetry"] = metrics.asymmetry(radii, cfg)
    out["dispersion"] = metrics.dispersion(tracks, radii, clouds, cfg)
    out["solidity"] = metrics.solidity(tracks, radii, clouds, cfg)
    out["n_clouds"] = np.bincount(fix, minlength=len(tracks))
    edge = clouds["touches_edge"].to_numpy(dtype=bool)
    out["n_edge_clouds"] = np.bincount(fix[edge], minlength=len(tracks))
    out["n_quadrants"] = n_quadrants
    out["radius_source"] = source
    out["error"] = errors
    if cfg.get("rpb", {}).get("enabled", False):
        values, rpb_errors = storm_rpb(out, cfg, workers)
        out[rpb.COLUMNS] = values
        out["rpb_error"] = rpb_errors
    return out, clouds
