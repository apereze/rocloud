"""Inspect the GPM MERGIR grid served by Earthdata Cloud OPeNDAP.

Reads only the coordinate vectors and a 3x3 Tb patch of one hourly granule,
locates the 130W-10W, 0-60N crop that ROCLOUD 2.3 read from D:/IR, and
compares the true pixel coordinates with the fixed grid assumed by the legacy
function ``convcoor`` (origin 130W, 0N; dlon 0.036392212, dlat 0.036388397).

Usage (from the repository root, environment ``rocloud`` active):
    python scripts/inspect_mergir_grid.py --stamp 2010062418
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

URL = (
    "https://opendap.earthdata.nasa.gov/collections/C1432254058-GES_DISC/"
    "granules/GPM_MERGIR.1%3Amerg_{stamp}_4km-pixel.nc4"
)
# grid assumed by legacy convcoor (legacy/ROCLoud_V2.3.py)
LEG_LON0, LEG_LAT0 = -130.0, 0.0
LEG_DLON, LEG_DLAT = 0.036392212, 0.036388397
CROP_LON, CROP_LAT = (-130.0, -10.0), (0.0, 60.0)
KM_PER_DEG = 111.32  # at the equator; zonal distances scale with cos(lat)
ALL = slice(None)  # whole variable


def open_pydap(url):
    """DAP4 through pydap, with the Earthdata session from earthaccess."""
    import earthaccess
    from pydap.client import open_url

    earthaccess.login(strategy="netrc")
    session = earthaccess.get_requests_https_session()
    ds = open_url(url, session=session, protocol="dap4")

    def get(name, index=ALL):
        key = name if name in ds.keys() else "/" + name
        return np.asarray(ds[key][index].data)

    return get


def open_netcdf4(url, dap4):
    """DAP2 or DAP4 through netCDF4-C, with credentials from ~/.dodsrc."""
    import netCDF4

    ds = netCDF4.Dataset(url + "#mode=dap4" if dap4 else url)

    def get(name, index=ALL):
        return np.ma.filled(ds.variables[name][index], np.nan)

    return get


def crop_indices(coord, lo, hi):
    """Index ranges of the crop under two conventions: centre inside the box,
    or nearest centre to each edge."""
    inside = np.flatnonzero((coord >= lo) & (coord <= hi))
    near = (int(np.argmin(np.abs(coord - lo))), int(np.argmin(np.abs(coord - hi))))
    return {
        "inside": [int(inside[0]), int(inside[-1])],
        "inside_n": int(inside.size),
        "inside_first_last": [float(coord[inside[0]]), float(coord[inside[-1]])],
        "nearest": list(near),
        "nearest_first_last": [float(coord[near[0]]), float(coord[near[1]])],
    }


def legacy_error(coord, start, n, origin, step):
    """True minus legacy coordinate (deg) at the first, middle and last pixel."""
    k = np.array([0, n // 2, n - 1])
    err = np.round(coord[start + k] - (origin + step * k), 5).tolist()
    return dict(zip(["first", "middle", "last"], err, strict=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stamp", default="2010062418", help="YYYYMMDDHH (UTC)")
    parser.add_argument("--center", nargs=2, type=float, default=[15.9, -82.0],
                        metavar=("LAT", "LON"), help="point for the Tb patch")
    parser.add_argument("--out", type=Path, default=Path("outputs/diagnostics"))
    args = parser.parse_args()
    url = URL.format(stamp=args.stamp)

    # try every client, keep the first that works for the data reads
    clients = {
        "pydap_dap4": lambda: open_pydap(url),
        "netcdf4_dap2": lambda: open_netcdf4(url, dap4=False),
        "netcdf4_dap4": lambda: open_netcdf4(url, dap4=True),
    }
    status, get = {}, None
    for name, opener in clients.items():
        try:
            g = opener()
            g("lat")
            status[name] = "ok"
            get = get or g
        except Exception as exc:  # report and continue with the next client
            status[name] = f"{type(exc).__name__}: {exc}"[:300]
    if get is None:
        raise SystemExit("No client could open the granule:\n"
                         + json.dumps(status, indent=2))

    lon, lat, time = get("lon"), get("lat"), get("time")
    dlon, dlat = np.diff(lon), np.diff(lat)
    clon = crop_indices(lon, *CROP_LON)
    clat = crop_indices(lat, *CROP_LAT)

    # legacy coordinates vs true coordinates for the "inside" crop
    j0, nj = clon["inside"][0], clon["inside_n"]
    i0, ni = clat["inside"][0], clat["inside_n"]
    err_lon = legacy_error(lon, j0, nj, LEG_LON0, LEG_DLON)
    err_lat = legacy_error(lat, i0, ni, LEG_LAT0, LEG_DLAT)

    # 3x3 Tb patch at the requested point, first half hour (HH:00, as in 2.3)
    ic = int(np.argmin(np.abs(lat - args.center[0])))
    jc = int(np.argmin(np.abs(lon - args.center[1])))
    patch = get("Tb", (slice(0, 1), slice(ic - 1, ic + 2), slice(jc - 1, jc + 2)))

    report = {
        "url": url,
        "clients": status,
        "shape": {"time": int(time.size), "lat": int(lat.size), "lon": int(lon.size)},
        "time_raw": np.asarray(time).tolist(),
        "lon_first_last": [float(lon[0]), float(lon[-1])],
        "lat_first_last": [float(lat[0]), float(lat[-1])],
        "lat_ascending": bool(dlat[0] > 0),
        "dlon_median_min_max": [float(np.median(dlon)), float(dlon.min()),
                                float(dlon.max())],
        "dlat_median_min_max": [float(np.median(dlat)), float(dlat.min()),
                                float(dlat.max())],
        "crop_lon": clon,
        "crop_lat": clat,
        "error_definition": "true minus legacy coordinate",
        "legacy_error_lon_deg": err_lon,
        "legacy_error_lat_deg": err_lat,
        "legacy_error_lon_km_at_25N": {
            k: round(v * KM_PER_DEG * np.cos(np.radians(25)), 2)
            for k, v in err_lon.items()
        },
        "legacy_error_lat_km": {
            k: round(v * KM_PER_DEG, 2) for k, v in err_lat.items()
        },
        "tb_patch_K": np.round(np.asarray(patch, dtype=float).squeeze(), 2).tolist(),
        "tb_patch_center": [float(lat[ic]), float(lon[jc])],
    }

    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"mergir_grid_{args.stamp}.json"
    path.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print(f"\nReport written to {path}")


if __name__ == "__main__":
    main()
