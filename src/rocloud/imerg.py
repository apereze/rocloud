"""GPM IMERG Final V07 precipitation around each fix, for the RPB (V8).

The radius of the precipitation band (RPB, ``RORB.py`` of 2.3) uses the
half-hourly IMERG field: each granule holds the mean rate (mm/h) over its half
hour, ``3B-HHR.MS.MRG.3IMERG.YYYYMMDD-SHHMMSS-EHHMMSS.MMMM.V07B.HDF5`` with
MMMM the minutes since 00 UTC of its start. ``rpb.time_window`` sets which half
hours represent a fix (their rates are averaged):

``half_hour_after``
    the half hour that starts at the fix time (2.3, one granule);
``hour_centered``
    fix - 30 min to fix + 30 min (two granules; version 3);
``three_hour_centered``
    fix - 90 min to fix + 90 min (six granules), the support of the TRMM 3B42
    3-hourly rates with which the 2.5 mm/h threshold was used in the literature.

The window around the fix is the one of the IR (``mergir.window_bounds``). The
granules are read over OPeNDAP (DAP4; the variables live in the HDF5 group
``Grid``, with dimensions time x lon x lat). Only the rain mask of the window
(mean rate >= ``rpb.threshold_mm_h``) and its missing pixels are stored
(``paths.rain_cache``, bit-packed), like the cloud masks of the IR. IMERG V07
Final starts on 2000-06-01: earlier fixes have no RPB.
"""

from __future__ import annotations

import logging
import os
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from .mergir import RETRYABLE, window_bounds

log = logging.getLogger(__name__)

STEPS = {"half_hour_after": [0], "hour_centered": [-30, 0],
         "three_hour_centered": [-90, -60, -30, 0, 30, 60]}


def half_hours(fix_time, rule: str) -> list[pd.Timestamp]:
    """Start times of the half-hourly granules that represent a fix."""
    t = pd.Timestamp(fix_time).floor("30min")
    if rule not in STEPS:
        raise ValueError(f"unknown rpb.time_window {rule!r}")
    return [t + pd.Timedelta(minutes=m) for m in STEPS[rule]]


def granule_url(start, cfg: dict) -> str:
    start = pd.Timestamp(start)
    end = start + pd.Timedelta(minutes=29, seconds=59)
    return cfg["rpb"]["opendap_url"].format(
        date=f"{start:%Y%m%d}", start=f"{start:%H%M%S}", end=f"{end:%H%M%S}",
        minute=f"{start.hour * 60 + start.minute:04d}")


def _open_remote(url: str, group: str | None) -> xr.Dataset:
    """Lazy dataset over OPeNDAP (separate function so tests can replace it)."""
    return xr.open_dataset(url, engine="netcdf4", group=group)


def rate_subset(url: str, bounds, cfg: dict) -> xr.DataArray:
    """Window of one half hour with one DAP4 request (``rpb.access: dap4_subset``).

    IMERG grid: lon -179.95..179.95 and lat -89.95..89.95 every 0.1 degree,
    stored time x lon x lat; the coordinates come with the data.
    """
    from . import dap

    lat0, lat1, lon0, lon1 = bounds
    i0 = max(int(np.floor((lon0 + 179.95) / 0.1)) - 1, 0)
    i1 = min(int(np.ceil((lon1 + 179.95) / 0.1)) + 1, 3599)
    j0 = max(int(np.floor((lat0 + 89.95) / 0.1)) - 1, 0)
    j1 = min(int(np.ceil((lat1 + 89.95) / 0.1)) + 1, 1799)
    group = cfg["rpb"].get("group")
    prefix = f"/{group}/" if group else "/"
    var = cfg["rpb"]["variable"]
    ce = (f"{prefix}{var}[0][{i0}:{i1}][{j0}:{j1}];{prefix}lon[{i0}:{i1}];"
          f"{prefix}lat[{j0}:{j1}]")
    values, c = dap.read_subset(url, ce, var, ["lon", "lat"])
    rate = xr.DataArray(values.reshape(c["lon"].size, c["lat"].size).T,
                        dims=("lat", "lon"), coords={"lat": c["lat"], "lon": c["lon"]})
    return rate.sel(lat=slice(lat0, lat1), lon=slice(lon0, lon1))


def read_rate(start, bounds, cfg: dict, tries: int = 5) -> xr.DataArray:
    """Mean rate (mm/h, NaN missing) of one half hour in the window, lat x lon."""
    url = granule_url(start, cfg)
    lat0, lat1, lon0, lon1 = bounds
    for attempt in range(tries):
        try:
            if cfg["rpb"].get("access", "dap4_subset") == "dap4_subset":
                rate = rate_subset(url, bounds, cfg)
                break
            with _open_remote(url, cfg["rpb"].get("group")) as ds:
                rate = ds[cfg["rpb"]["variable"]]
                if "time" in rate.dims:
                    rate = rate.isel(time=0)
                rate = rate.sel(lat=slice(lat0, lat1), lon=slice(lon0, lon1))
                rate = rate.transpose("lat", "lon").load()
            break
        except RETRYABLE as exc:
            if attempt == tries - 1:
                raise OSError(f"OPeNDAP {url}: {exc}") from exc
            log.warning("OPeNDAP %s failed (%s); retrying", url[-60:], str(exc)[:200])
            time.sleep(15 * (attempt + 1))
    values = np.asarray(rate.values, dtype=np.float32)
    values[values < 0] = np.nan               # fill values left by the decoder
    return rate.copy(data=values)


def rain_path(fix_time, bounds, cfg: dict) -> Path:
    lat0, lat1, lon0, lon1 = bounds
    rule = cfg["rpb"]["time_window"]
    name = (f"rain_{pd.Timestamp(fix_time):%Y%m%d%H%M}_{rule}_"
            f"{lat0}_{lat1}_{lon0}_{lon1}.npz")
    return Path(cfg["paths"]["rain_cache"]) / name


def _save(path: Path, rain, missing, lat, lon, threshold: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"{path.name}.{os.getpid()}.part")
    with open(part, "wb") as fh:
        np.savez_compressed(fh, rain=np.packbits(rain), missing=np.packbits(missing),
                            shape=np.array(rain.shape), lat=np.asarray(lat, float),
                            lon=np.asarray(lon, float),
                            threshold_mm_h=np.float64(threshold))
    part.replace(path)


def _load(path: Path, threshold: float):
    with np.load(path) as z:
        if float(z["threshold_mm_h"]) != float(threshold):
            return None
        shape = tuple(int(n) for n in z["shape"])
        n = shape[0] * shape[1]
        rain = np.unpackbits(z["rain"], count=n).reshape(shape).astype(bool)
        missing = np.unpackbits(z["missing"], count=n).reshape(shape).astype(bool)
        return rain, missing, z["lat"].copy(), z["lon"].copy()


def rain_mask(fix_time, lon: float, lat: float, r_out_km: float, cfg: dict):
    """(rain, missing, lat, lon) of the window of a fix: rain where the mean rate
    of the half hours of ``rpb.time_window`` reaches the threshold."""
    bounds = window_bounds(lon, lat, r_out_km, cfg)
    threshold = cfg["rpb"]["threshold_mm_h"]
    path = rain_path(fix_time, bounds, cfg)
    if path.exists():
        cached = _load(path, threshold)
        if cached is not None:
            return cached
    rates = [read_rate(s, bounds, cfg) for s in half_hours(fix_time,
                                                          cfg["rpb"]["time_window"])]
    stack = np.stack([r.values for r in rates])
    missing = np.isnan(stack).all(axis=0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)   # all-NaN pixels
        mean = np.nanmean(stack, axis=0)
    rain = ~missing & (mean >= threshold)
    lat_c, lon_c = rates[0]["lat"].values, rates[0]["lon"].values
    _save(path, rain, missing, lat_c, lon_c, threshold)
    return rain, missing, lat_c, lon_c


def available(fix_time, cfg: dict) -> bool:
    """Whether IMERG V07 Final covers the half hours of a fix
    (``rpb.first_date`` to ``rpb.last_date``, both days included)."""
    steps = half_hours(fix_time, cfg["rpb"]["time_window"])
    if min(steps) < pd.Timestamp(cfg["rpb"]["first_date"]):
        return False
    last = cfg["rpb"].get("last_date")
    return last is None or max(steps) < pd.Timestamp(last) + pd.Timedelta(days=1)


def _fetch(job) -> str:
    t, lon, lat, r_out, cfg = job
    try:
        rain_mask(t, lon, lat, r_out, cfg)
        return "ok"
    except Exception as exc:  # recorded per fix
        log.error("rain %s: %s", t, exc)
        return f"error: {exc}"


def _stalled(job) -> str:
    return "error: stalled (no answer from the server)"


def prefetch(tracks: pd.DataFrame, cfg: dict, workers: int = 4) -> dict:
    """Fill the rain-mask cache for every fix that can have an RPB; returns
    ``{fix time: "ok" | "error: ..."}``. Independent of the IR, so it can run
    while the IR windows are being read."""
    from .pool import run_jobs, stall_seconds

    max_lat = cfg["quadrants"]["max_fix_lat_deg"]
    jobs = [(f.time, f.lon, f.lat, f.r_out_km, cfg)
            for f in tracks.itertuples(index=False)
            if np.isfinite(f.r_out_km) and f.lat <= max_lat and available(f.time, cfg)]
    status = run_jobs(_fetch, jobs, max(workers, 2), stall_seconds(cfg), _stalled)
    return {job[0]: v for job, v in zip(jobs, status, strict=True)}
