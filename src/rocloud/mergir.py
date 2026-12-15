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

With ``ir.domain: window`` (version 3) the image is a window around each fix
instead of the fixed crop: r_out plus ``ir.window.margin_deg`` on each side
(longitude widened by 1/cos(latitude)), so the whole track can be processed and
clouds that touch the search circle fit in the image. Windows are cut from a
cached crop of the hour when there is one (the regression sample; the window is
then limited to the crop), else read from OPeNDAP; with
``ir.window.cache: masks`` only the cloud mask of the window is stored
(``paths.mask_cache``, bit-packed and compressed, tens of kB per fix), because
the segmentation needs nothing else: a re-run reads the mask instead of
downloading again. A mask is valid for the threshold it was made with.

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

import numpy as np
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


def ir_image(fix_time, cfg: dict, lon: float | None = None, lat: float | None = None,
             r_out_km: float | None = None) -> xr.DataArray:
    """Tb (K, NaN = missing) of the image used for a fix, with coordinates.

    With ``ir.domain: window`` the fix position and r_out are required.
    """
    if cfg["ir"].get("domain", "crop") == "window":
        if lon is None or lat is None or r_out_km is None:
            raise ValueError("ir.domain: window needs the fix lon, lat and r_out_km")
        return ir_window(fix_time, lon, lat, r_out_km, cfg)
    t = image_time(fix_time, cfg["ir"]["time_rule"])
    ds = get_granule(granule_stamp(t), cfg)
    tb = ds["Tb"].sel(time=t, method="nearest", tolerance=HALF_HOUR_TOLERANCE)
    tb.attrs["rocloud_source"] = ds.attrs["rocloud_source"]
    return tb


def window_bounds(lon: float, lat: float, r_out_km: float, cfg: dict):
    """(lat_min, lat_max, lon_min, lon_max) of the window around a fix."""
    half_lat = float(r_out_km) / 111.0 + cfg["ir"]["window"]["margin_deg"]
    edge = min(abs(lat) + half_lat, 75.0)            # poleward edge of the window
    half_lon = min(half_lat / np.cos(np.radians(edge)), 90.0)
    return (round(max(lat - half_lat, -60.0), 1), round(min(lat + half_lat, 60.0), 1),
            round(max(lon - half_lon, -180.0), 1), round(min(lon + half_lon, 180.0), 1))


def _cut(tb: xr.DataArray, bounds) -> xr.DataArray:
    lat0, lat1, lon0, lon1 = bounds
    return tb.sel(lat=slice(lat0, lat1), lon=slice(lon0, lon1))


# native MERGIR grid (9896 x 3298): coordinates of the crop corner of 2.3
# (indices 1648, 1374) and spacing; used only to choose the indices of a
# subset request, the coordinates themselves come with the data
NATIVE_LAT0, NATIVE_J0, NATIVE_DLAT = -0.018191738, 1648, 120.0 / 3298
NATIVE_LON0, NATIVE_I0, NATIVE_DLON = -129.99798584, 1374, 360.0 / 9896
NATIVE_NLAT, NATIVE_NLON = 3298, 9896


def _index_range(lo, hi, x0, i0, dx, n):
    first = int(np.floor((lo - x0) / dx)) + i0 - 2
    last = int(np.ceil((hi - x0) / dx)) + i0 + 2
    return max(first, 0), min(last, n - 1)


def window_subset(url: str, t, bounds) -> xr.DataArray:
    """Window of one half hour with one DAP4 request (``ir.access: dap4_subset``)."""
    from . import dap

    lat0, lat1, lon0, lon1 = bounds
    j0, j1 = _index_range(lat0, lat1, NATIVE_LAT0, NATIVE_J0, NATIVE_DLAT, NATIVE_NLAT)
    i0, i1 = _index_range(lon0, lon1, NATIVE_LON0, NATIVE_I0, NATIVE_DLON, NATIVE_NLON)
    k = 0 if pd.Timestamp(t).minute < 15 else 1        # HH:00 or HH:30 of the hour
    ce = f"/Tb[{k}][{j0}:{j1}][{i0}:{i1}];/lat[{j0}:{j1}];/lon[{i0}:{i1}]"
    values, c = dap.read_subset(url, ce, "Tb", ["lat", "lon"])
    tb = xr.DataArray(values.reshape(c["lat"].size, c["lon"].size), dims=("lat", "lon"),
                      coords={"lat": c["lat"], "lon": c["lon"]}, attrs={"units": "K"})
    return _cut(tb, bounds)


def mask_path(t, bounds, cfg: dict) -> Path:
    lat0, lat1, lon0, lon1 = bounds
    name = f"mask_{pd.Timestamp(t):%Y%m%d%H%M}_{lat0}_{lat1}_{lon0}_{lon1}.npz"
    return Path(cfg["paths"]["mask_cache"]) / name


def save_mask(tb: xr.DataArray, path: Path, threshold_c: float) -> None:
    """Cloud mask (Tb - 273.15 <= threshold) and missing pixels, bit-packed."""
    tc = np.asarray(tb.values, dtype=np.float32) - np.float32(273.15)
    missing = np.isnan(tc)
    with np.errstate(invalid="ignore"):
        cloud = ~missing & ~(tc > np.float32(threshold_c))
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"{path.name}.{os.getpid()}.part")
    with open(part, "wb") as fh:
        np.savez_compressed(fh, cloud=np.packbits(cloud), missing=np.packbits(missing),
                            shape=np.array(cloud.shape),
                            lat=np.asarray(tb["lat"].values, dtype=np.float64),
                            lon=np.asarray(tb["lon"].values, dtype=np.float64),
                            threshold_c=np.float64(threshold_c),
                            source=str(tb.attrs.get("rocloud_source", "")))
    part.replace(path)


def load_mask(path: Path, cfg: dict) -> xr.DataArray | None:
    """Pseudo-Tb from a stored mask (200 K cloud, 300 K clear, NaN missing), or
    None if it was made with another threshold."""
    seg = cfg["segmentation"]
    with np.load(path) as z:
        if float(z["threshold_c"]) != float(seg["tb_threshold_c"]):
            return None
        if seg["drop_coldest_when_complete"]:
            raise ValueError("cloud masks need drop_coldest_when_complete: false")
        shape = tuple(int(n) for n in z["shape"])
        size = shape[0] * shape[1]
        cloud = np.unpackbits(z["cloud"], count=size).reshape(shape).astype(bool)
        missing = np.unpackbits(z["missing"], count=size).reshape(shape).astype(bool)
        lat, lon = z["lat"], z["lon"]
    tb = np.where(cloud, 200.0, 300.0).astype(np.float32)
    tb[missing] = np.nan
    return xr.DataArray(tb, dims=("lat", "lon"), coords={"lat": lat, "lon": lon},
                        attrs={"units": "K", "rocloud_source": f"mask:{path}"})


# errors of a failed OPeNDAP read: the access error itself, or a dataset that
# arrives without decoded coordinates when the server fails half-way (seen as
# HTTP 401 while reading the DMR++ under load); all are retried
RETRYABLE = (OSError, TypeError, KeyError, ValueError, RuntimeError)


def ir_window(fix_time, lon: float, lat: float, r_out_km: float, cfg: dict,
              tries: int = 5) -> xr.DataArray:
    """Tb of the window around one fix (``ir.domain: window``)."""
    t = image_time(fix_time, cfg["ir"]["time_rule"])
    stamp = granule_stamp(t)
    bounds = window_bounds(lon, lat, r_out_km, cfg)
    use_masks = cfg["ir"]["window"]["cache"] == "masks"
    for source in cfg["ir"]["sources"]:
        if source == "cache":
            path = cached_file(Path(cfg["paths"]["ir_cache"]), stamp)
            if path is not None:
                # a cached crop limits the window to the crop (regression sample)
                with xr.open_dataset(path) as ds:
                    tb = ds["Tb"].sel(time=t, method="nearest",
                                      tolerance=HALF_HOUR_TOLERANCE)
                    tb = _cut(tb, bounds).load()
                tb.attrs["rocloud_source"] = f"cache:{path}"
                return tb
            path = mask_path(t, bounds, cfg)
            if use_masks and path.exists():
                tb = load_mask(path, cfg)
                if tb is not None:
                    return tb
        elif source == "opendap":
            url = cfg["ir"]["opendap_url"].format(stamp=stamp)
            subset = cfg["ir"].get("access", "dap4_subset") == "dap4_subset"
            for attempt in range(tries):
                try:
                    if subset:
                        tb = window_subset(url, t, bounds)
                    else:
                        with _open_remote(url) as ds:
                            tb = _cut(ds["Tb"].sel(time=t, method="nearest",
                                                   tolerance=HALF_HOUR_TOLERANCE),
                                      bounds).load()
                    break
                except RETRYABLE as exc:
                    if attempt == tries - 1:
                        raise OSError(f"OPeNDAP {stamp}: {exc}") from exc
                    log.warning("OPeNDAP %s failed (%s); retrying",
                                stamp, str(exc)[:200])
                    time.sleep(15 * (attempt + 1))
            tb.attrs["rocloud_source"] = f"opendap:{url}"
            if use_masks:
                save_mask(tb, mask_path(t, bounds, cfg),
                          cfg["segmentation"]["tb_threshold_c"])
            return tb
        else:
            raise ValueError(f"unknown IR source {source!r}")
    raise FileNotFoundError(f"window {stamp} {bounds} not found in "
                            f"{cfg['ir']['sources']}")


def _fetch(stamp: str, cfg: dict) -> str:
    return get_granule(stamp, cfg).attrs["rocloud_source"].split(":")[0]


def prefetch(fix_times, cfg: dict, workers: int = 4) -> dict:
    """Fill the cache for all fixes in parallel; returns ``{stamp: source}``.

    Processes instead of threads: the netCDF-C and HDF5 libraries are not
    thread safe. Failures are reported per granule instead of stopping.
    """
    if cfg["ir"].get("domain", "crop") == "window":
        return {}  # windows are read by the workers of run_storm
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
