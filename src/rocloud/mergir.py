"""GPM MERGIR infrared images: choice of image, local cache and OPeNDAP crop.

``ir_image(fix_time, cfg)`` returns the brightness temperature (K, float32,
NaN where missing) of the image used for a fix, as an ``xarray.DataArray`` with
its real ``lat`` and ``lon`` coordinates. The hourly granule is looked for in
the sources of ``cfg["ir"]["sources"]``, in order:

``cache``
    ``merg_YYYYMMDDHH_4km-pixel.nc4`` (or the ``.nc4.nc4`` name of the files
    downloaded for 2.3) in ``cfg["paths"]["ir_cache"]``.
``opendap``
    the window ``cfg["ir"]["crop"]`` of the granule on Earthdata Cloud, read
    lazily with xarray so only the crop is transferred (about 15 MB for both
    half hours), then written to the cache with the encoding of the 2.3 files
    (float32 K, ``_FillValue = -9999``). Credentials come from ``~/.netrc``
    through ``~/.dodsrc``.

Replaces ``lec_imag`` of ROCLOUD 2.3, which opened ``D:/IR/...`` with
``netCDF4.Dataset`` (never closed), always took the first half hour, returned
a bare array without coordinates and converted to Celsius; the conversion now
belongs to the segmentation.
"""

from __future__ import annotations

import logging
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import xarray as xr

log = logging.getLogger(__name__)

FILL = -9999.0
NAME = "merg_{stamp}_4km-pixel.nc4"
LEGACY_NAME = "merg_{stamp}_4km-pixel.nc4.nc4"  # files downloaded for 2.3
HALF_HOUR_TOLERANCE = pd.Timedelta("1min")  # stored times are not exact


def image_time(fix_time, rule: str) -> pd.Timestamp:
    """Nominal time of the image used for a fix.

    ``floor_hour``: HH:00 of the hourly file (2.3); ``nearest_half_hour``:
    closest of the two half-hourly images (version 3).
    """
    t = pd.Timestamp(fix_time)
    if rule == "floor_hour":
        return t.floor("h")
    if rule == "nearest_half_hour":
        return t.round("30min")
    raise ValueError(f"unknown time rule {rule!r}")


def granule_stamp(t) -> str:
    """``YYYYMMDDHH`` of the hourly granule that contains time ``t``."""
    return pd.Timestamp(t).floor("h").strftime("%Y%m%d%H")


def cached_file(cache_dir, stamp: str) -> Path | None:
    for name in (NAME, LEGACY_NAME):
        path = Path(cache_dir) / name.format(stamp=stamp)
        if path.exists():
            return path
    return None


def crop_index(cfg: dict) -> dict:
    """``isel`` slices of the configured window (inclusive indices in YAML)."""
    lat = cfg["ir"]["crop"]["lat_index"]
    lon = cfg["ir"]["crop"]["lon_index"]
    return {"lat": slice(lat[0], lat[1] + 1), "lon": slice(lon[0], lon[1] + 1)}


def _open_remote(url: str) -> xr.Dataset:
    """Lazy dataset over OPeNDAP (separate function so tests can replace it)."""
    return xr.open_dataset(url, engine="netcdf4")


def download_crop(stamp: str, cfg: dict, tries: int = 3) -> xr.Dataset:
    """Configured window of one granule, both half hours, loaded in memory."""
    url = cfg["ir"]["opendap_url"].format(stamp=stamp)
    for attempt in range(tries):
        try:
            with _open_remote(url) as ds:
                crop = ds[["Tb"]].isel(crop_index(cfg)).load()
            crop.attrs["source_url"] = url
            return crop
        except OSError as exc:
            if attempt == tries - 1:
                raise
            log.warning("OPeNDAP %s failed (%s); retrying", stamp, exc)
            time.sleep(10 * (attempt + 1))
    raise RuntimeError("unreachable")


def write_crop(ds: xr.Dataset, path: Path) -> None:
    """Write a crop with the encoding of the 2.3 files, atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    out = ds.copy()
    out.attrs["history"] = (
        f"{datetime.now(UTC):%Y-%m-%d %H:%M:%S} UTC written by rocloud.mergir "
        f"from {ds.attrs.get('source_url', 'unknown source')}"
    )
    encoding = {
        "Tb": {"dtype": "float32", "_FillValue": FILL, "zlib": True, "complevel": 4},
        "lat": {"_FillValue": None},
        "lon": {"_FillValue": None},
    }
    # unique temporary name: parallel workers never write the same file
    part = path.with_name(f"{path.name}.{os.getpid()}.part")
    out.to_netcdf(part, engine="netcdf4", format="NETCDF4", encoding=encoding)
    part.replace(path)


def get_granule(stamp: str, cfg: dict) -> xr.Dataset:
    """Crop of one hourly granule from the first source that has it."""
    cache_dir = Path(cfg["paths"]["ir_cache"])
    for source in cfg["ir"]["sources"]:
        if source == "cache":
            path = cached_file(cache_dir, stamp)
            if path is not None:
                with xr.open_dataset(path) as ds:
                    crop = ds.load()
                crop.attrs["rocloud_source"] = f"cache:{path}"
                return crop
        elif source == "opendap":
            crop = download_crop(stamp, cfg)
            write_crop(crop, cache_dir / NAME.format(stamp=stamp))
            crop.attrs["rocloud_source"] = "opendap"
            return crop
        else:
            raise ValueError(f"unknown IR source {source!r}")
    raise FileNotFoundError(f"granule {stamp} not found in {cfg['ir']['sources']}")


def ir_image(fix_time, cfg: dict) -> xr.DataArray:
    """Tb (K, NaN = missing) of the image used for a fix, with coordinates."""
    t = image_time(fix_time, cfg["ir"]["time_rule"])
    ds = get_granule(granule_stamp(t), cfg)
    tb = ds["Tb"].sel(time=t, method="nearest", tolerance=HALF_HOUR_TOLERANCE)
    tb.attrs["rocloud_source"] = ds.attrs["rocloud_source"]
    return tb


def _fetch(stamp: str, cfg: dict) -> str:
    return get_granule(stamp, cfg).attrs["rocloud_source"].split(":")[0]


def prefetch(fix_times, cfg: dict, workers: int = 4) -> dict:
    """Fill the cache for all fixes in parallel; returns ``{stamp: source}``.

    Processes instead of threads: the netCDF-C and HDF5 libraries are not
    thread safe. Failures are reported per granule instead of stopping.
    """
    stamps = sorted({granule_stamp(image_time(t, cfg["ir"]["time_rule"]))
                     for t in fix_times})
    result = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_fetch, s, cfg): s for s in stamps}
        for future in as_completed(futures):
            stamp = futures[future]
            try:
                result[stamp] = future.result()
            except Exception as exc:  # recorded, not raised: one bad granule
                result[stamp] = f"error: {exc}"
                log.error("granule %s: %s", stamp, exc)
    return result
