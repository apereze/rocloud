"""Build the IR image cache for the ROCLOUD 2.3 regression cases.

For every fix of ``tests/data/regression/{alex2010,john2024}_input.dat`` the
script places ``merg_YYYYMMDDHH_4km-pixel.nc4.nc4`` in the cache folder:

* copied byte for byte from the legacy backup when it exists there (Alex 2010);
* otherwise rebuilt from Earthdata Cloud OPeNDAP with the legacy crop
  ``Tb[0:1][1648:2748][1374:4673]`` and the legacy encoding (float32 K,
  ``_FillValue = -9999``), so the unmodified 2.3 reader sees the same arrays.

With ``--parity`` each copied file is also compared with the cloud window.
A manifest (CSV) with source, SHA-256 and parity of each file is written next
to the images.

Usage (repository root, environment ``rocloud`` active):
    python scripts/build_regression_ir.py --legacy-dir /mnt/e/RESPALDO_MAESTRIA/IR
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path

import netCDF4
import numpy as np
import pandas as pd

URL = (
    "https://opendap.earthdata.nasa.gov/collections/C1432254058-GES_DISC/"
    "granules/GPM_MERGIR.1%3Amerg_{stamp}_4km-pixel.nc4"
)
# legacy crop, inclusive native indices (history attribute of the D:/IR files)
ROWS = slice(1648, 2749)  # 0.018S - 40.006N, 1101 rows
COLS = slice(1374, 4674)  # 129.998W - 9.986W, 3300 columns
FILL = -9999.0
REG = Path("tests/data/regression")
CASES = {"alex2010": REG / "alex2010_input.dat", "john2024": REG / "john2024_input.dat"}


def fname(stamp):
    return f"merg_{stamp}_4km-pixel.nc4.nc4"


def stamps(path):
    """YYYYMMDDHH of every fix in a legacy input file (hourly image, as in 2.3)."""
    df = pd.read_csv(path, header=None, usecols=[0, 1], names=["date", "time"])
    return [f"{d}{t // 100:02d}" for d, t in zip(df["date"], df["time"], strict=True)]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def open_cloud(stamp, tries=3):
    """Open one granule by OPeNDAP (DAP2, credentials in ~/.dodsrc), with retries."""
    for k in range(tries):
        try:
            return netCDF4.Dataset(URL.format(stamp=stamp))
        except OSError:
            if k == tries - 1:
                raise
            time.sleep(10 * (k + 1))


def rebuild(stamp, dest):
    """Write the legacy crop of one granule with the legacy encoding."""
    src = open_cloud(stamp)
    tb = src["Tb"][:, ROWS, COLS].astype(np.float32)  # masked, int16 -> float32
    part = dest.with_suffix(".part")
    with netCDF4.Dataset(part, "w", format="NETCDF4") as dst:
        dst.createDimension("time", tb.shape[0])
        dst.createDimension("lat", tb.shape[1])
        dst.createDimension("lon", tb.shape[2])
        for name, index in (("time", slice(None)), ("lat", ROWS), ("lon", COLS)):
            var = src[name]
            out = dst.createVariable(name, var.dtype, (name,))
            # reserved attributes (_FillValue, _ChunkSizes, ...) are not copied
            out.setncatts({k: var.getncattr(k) for k in var.ncattrs()
                           if not k.startswith("_")})
            out[:] = var[index]
        out = dst.createVariable("Tb", "f4", ("time", "lat", "lon"),
                                 fill_value=FILL, zlib=True, complevel=4)
        out.units = "K"
        out[:] = tb
        dst.history = (f"{datetime.now(UTC):%Y-%m-%d %H:%M:%S} UTC rebuilt by "
                       f"scripts/build_regression_ir.py from {URL.format(stamp=stamp)}"
                       "?Tb[0:1][1648:2748][1374:4673],time,lat[1648:2748],"
                       "lon[1374:4673]")
    src.close()
    part.replace(dest)


def parity(stamp, path):
    """Max |difference| (K) and mask equality between a file and the cloud window."""
    src = open_cloud(stamp)
    with netCDF4.Dataset(path) as old:
        a = old["Tb"][:]
        b = src["Tb"][:, ROWS, COLS]
    src.close()
    same_mask = bool(np.array_equal(np.ma.getmaskarray(a), np.ma.getmaskarray(b)))
    both = ~(np.ma.getmaskarray(a) | np.ma.getmaskarray(b))
    diff = np.abs(np.asarray(a, float)[both] - np.asarray(b, float)[both])
    return same_mask, float(diff.max()) if diff.size else 0.0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--legacy-dir", type=Path, default=None,
                        help="folder with the original D:/IR files, if available")
    parser.add_argument("--cache", type=Path,
                        default=Path("data/interim/ir_regression"))
    parser.add_argument("--parity", action="store_true",
                        help="compare every copied legacy file with the cloud")
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)

    rows = []
    for case, path in CASES.items():
        for stamp in stamps(path):
            dest = args.cache / fname(stamp)
            legacy = args.legacy_dir / fname(stamp) if args.legacy_dir else None
            if dest.exists():
                source = "cached"
            elif legacy is not None and legacy.exists():
                shutil.copy2(legacy, dest)
                source = "legacy_copy"
            else:
                rebuild(stamp, dest)
                source = "opendap_rebuild"
            row = {"case": case, "stamp": stamp, "source": source,
                   "bytes": dest.stat().st_size, "sha256": sha256(dest),
                   "same_mask": "", "max_abs_diff_K": ""}
            if args.parity and source == "legacy_copy":
                row["same_mask"], row["max_abs_diff_K"] = parity(stamp, dest)
            with netCDF4.Dataset(dest) as ds:
                row["n_missing_t0"] = int(np.ma.count_masked(ds["Tb"][0]))
                row["shape"] = "x".join(map(str, ds["Tb"].shape))
            rows.append(row)
            print(f"{case} {stamp} {source:16s} {row['shape']} "
                  f"missing={row['n_missing_t0']} {row['max_abs_diff_K']}", flush=True)

    manifest = args.cache / "MANIFEST.csv"
    with manifest.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    sources = pd.Series([r["source"] for r in rows]).value_counts().to_dict()
    print(f"\n{len(rows)} files in {args.cache}: {sources}\nManifest: {manifest}")


if __name__ == "__main__":
    main()
