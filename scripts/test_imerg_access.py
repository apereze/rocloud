"""Try the ways of reading a window of MERGIR and IMERG V07 (diagnostic, V8).

The DAP4 reader of ``rocloud.imerg`` reached the server but the data requests
failed with 401 (the server could not read the granule's DMR++ for us). This
script tries, on the granule of 2010-06-25 12:00 UTC and the window 10-30N,
100-75W, four ways and reports time, shape and maximum rate of each:

1. DAP4 over HTTPS (``https://...#mode=dap4``) with xarray;
2. DAP4 subset as a netCDF-4 file (``.dap.nc4?dap4.ce=...``) with the
   Earthdata session of earthaccess;
3. GES DISC Hyrax on premises (gpm1, DAP2) with xarray;
4. the HDF5 file over HTTPS with byte ranges (earthaccess.open + h5netcdf).

Example (repository root, environment ``rocloud``):
    python scripts/test_imerg_access.py 2>&1 | tee outputs/diagnostics/imerg_access.txt
"""

from __future__ import annotations

import time
import traceback
from urllib.parse import quote

import earthaccess
import numpy as np
import xarray as xr

NAME = "3B-HHR.MS.MRG.3IMERG.20100625-S120000-E122959.0720.V07B.HDF5"
CLOUD = ("https://opendap.earthdata.nasa.gov/collections/C2723754847-GES_DISC/"
         f"granules/GPM_3IMERGHH.07%3A{NAME}")
GPM1 = ("https://gpm1.gesdisc.eosdis.nasa.gov/opendap/GPM_L3/GPM_3IMERGHH.07/2010/176/"
        f"{NAME}")
LAT, LON = (10.0, 30.0), (-100.0, -75.0)
# IMERG grid: lon -179.95..179.95, lat -89.95..89.95, step 0.1; stored time x lon x lat
I0, I1 = int((LON[0] + 179.95) / 0.1), int((LON[1] + 179.95) / 0.1)
J0, J1 = int((LAT[0] + 89.95) / 0.1), int((LAT[1] + 89.95) / 0.1)


def report(label, func):
    t0 = time.time()
    try:
        values = np.asarray(func(), dtype=float)
        values[values < 0] = np.nan
        print(f"OK   {label}: {time.time() - t0:.1f} s, shape {values.shape}, "
              f"max {np.nanmax(values):.2f} mm/h")
    except Exception as exc:
        print(f"FAIL {label}: {time.time() - t0:.1f} s, {type(exc).__name__}: {exc}")
        traceback.print_exc(limit=1)


def dap4_https():
    with xr.open_dataset(CLOUD + "#mode=dap4", engine="netcdf4", group="Grid") as ds:
        return ds["precipitation"].isel(time=0).sel(
            lat=slice(*LAT), lon=slice(*LON)).values


def dap4_subset_file():
    import netCDF4

    ce = (f"/Grid/precipitation[0][{I0}:{I1}][{J0}:{J1}];"
          f"/Grid/lon[{I0}:{I1}];/Grid/lat[{J0}:{J1}]")
    session = earthaccess.get_requests_https_session()
    r = session.get(f"{CLOUD}.dap.nc4?dap4.ce={quote(ce)}", timeout=120)
    r.raise_for_status()
    with netCDF4.Dataset("subset", memory=r.content) as nc:
        grid = nc["Grid"] if "Grid" in nc.groups else nc
        return grid["precipitation"][:]


def gpm1_dap2():
    with xr.open_dataset(GPM1, engine="netcdf4") as ds:
        print("     gpm1 variables:", list(ds.data_vars)[:8])
        name = next(v for v in ds.data_vars if "precipitation" in v.lower())
        return ds[name][0, I0:I1, J0:J1].values


def https_ranges():
    granules = earthaccess.search_data(short_name="GPM_3IMERGHH", version="07",
                                       temporal=("2010-06-25T12:00:00",
                                                 "2010-06-25T12:29:59"))
    f = earthaccess.open(granules[:1])[0]
    with xr.open_dataset(f, engine="h5netcdf", group="Grid") as ds:
        return ds["precipitation"].isel(time=0).sel(
            lat=slice(*LAT), lon=slice(*LON)).values


def mergir_cloud():
    url = ("https://opendap.earthdata.nasa.gov/collections/C1432254058-GES_DISC/"
           "granules/GPM_MERGIR.1%3Amerg_2001061100_4km-pixel.nc4")
    with xr.open_dataset(url, engine="netcdf4") as ds:
        return ds["Tb"].isel(time=0).sel(lat=slice(10, 12), lon=slice(-100, -98)).values


def gesdisc_https():
    """Plain HTTPS download of the first kB of a granule with our credentials:
    401 here means the Earthdata account cannot read GES DISC data."""
    session = earthaccess.get_requests_https_session()
    url = ("https://data.gesdisc.earthdata.nasa.gov/data/GPM_L3/GPM_3IMERGHH.07/"
           f"2010/176/{NAME}")
    r = session.get(url, headers={"Range": "bytes=0-1023"}, timeout=60)
    print(f"     status {r.status_code}, final url {r.url[:80]}")
    r.raise_for_status()
    return np.frombuffer(r.content[:8], dtype=np.uint8)


def main():
    earthaccess.login(strategy="netrc")
    report("0 MERGIR cloud OPeNDAP (worked at 10:46)", mergir_cloud)
    report("5 GES DISC HTTPS with our credentials", gesdisc_https)
    report("1 DAP4 over HTTPS", dap4_https)
    report("2 DAP4 subset as netCDF-4 file", dap4_subset_file)
    report("3 gpm1 DAP2", gpm1_dap2)
    report("4 HTTPS byte ranges (h5netcdf)", https_ranges)


if __name__ == "__main__":
    main()
