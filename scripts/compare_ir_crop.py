"""Compare an original ROCLOUD 2.3 IR crop (D:/IR) with Earthdata Cloud OPeNDAP.

Opens a legacy file ``merg_YYYYMMDDHH_4km-pixel.nc4.nc4``, reports its grid,
encoding of ``Tb`` and global attributes, locates its first pixel in the native
MERGIR grid, downloads the same window by OPeNDAP and compares ``Tb`` value by
value (both half hours if present).

Usage (repository root, environment ``rocloud`` active):
    python scripts/compare_ir_crop.py \
        /mnt/e/RESPALDO_MAESTRIA/IR/merg_2010062418_4km-pixel.nc4.nc4
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import netCDF4
import numpy as np

URL = (
    "https://opendap.earthdata.nasa.gov/collections/C1432254058-GES_DISC/"
    "granules/GPM_MERGIR.1%3Amerg_{stamp}_4km-pixel.nc4"
)
TB_ATTRS = ("_FillValue", "missing_value", "scale_factor", "add_offset", "units")


def var_info(var):
    """dtype, shape, dimensions and packing attributes of a netCDF variable."""
    info = {"dtype": str(var.dtype), "shape": list(var.shape),
            "dims": list(var.dimensions)}
    for name in TB_ATTRS:
        if name in var.ncattrs():
            value = var.getncattr(name)
            info[name] = value.item() if hasattr(value, "item") else value
    return info


def summary(a):
    """Min, max and masked count of a masked array."""
    a = np.ma.asarray(a)
    return {"min": float(a.min()), "max": float(a.max()),
            "n_masked": int(np.ma.count_masked(a))}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("legacy_file", type=Path)
    parser.add_argument("--out", type=Path, default=Path("outputs/diagnostics"))
    args = parser.parse_args()
    stamp = re.search(r"merg_(\d{10})_", args.legacy_file.name).group(1)

    old = netCDF4.Dataset(args.legacy_file)
    print("legacy variables:", list(old.variables), flush=True)
    new = netCDF4.Dataset(URL.format(stamp=stamp))  # DAP2, credentials in ~/.dodsrc

    lat_old, lon_old = old["lat"][:], old["lon"][:]
    lat_nat, lon_nat = new["lat"][:], new["lon"][:]
    # first legacy pixel in the native grid (nearest centre)
    i0 = int(np.argmin(np.abs(lat_nat - lat_old[0])))
    j0 = int(np.argmin(np.abs(lon_nat - lon_old[0])))
    ny, nx = lat_old.size, lon_old.size
    nt = old["Tb"].shape[0]

    report = {
        "legacy_file": str(args.legacy_file),
        "legacy_global_attrs": {k: str(old.getncattr(k))[:500] for k in old.ncattrs()},
        "legacy_dims": {k: len(v) for k, v in old.dimensions.items()},
        "legacy_Tb": var_info(old["Tb"]),
        "opendap_Tb": var_info(new["Tb"]),
        "legacy_lat_first_last": [float(lat_old[0]), float(lat_old[-1])],
        "legacy_lon_first_last": [float(lon_old[0]), float(lon_old[-1])],
        "native_start_index": {"lat": i0, "lon": j0},
        "start_offset_deg": {"lat": float(lat_old[0] - lat_nat[i0]),
                             "lon": float(lon_old[0] - lon_nat[j0])},
        "window_coords_equal": bool(
            np.array_equal(lat_old, lat_nat[i0:i0 + ny])
            and np.array_equal(lon_old, lon_nat[j0:j0 + nx])
        ),
        "legacy_time": np.asarray(old["time"][:]).tolist(),
        "half_hours": [],
    }

    for t in range(nt):
        a = old["Tb"][t, :, :]
        b = new["Tb"][t, i0:i0 + ny, j0:j0 + nx]
        same_mask = bool(np.array_equal(np.ma.getmaskarray(a), np.ma.getmaskarray(b)))
        both = ~(np.ma.getmaskarray(a) | np.ma.getmaskarray(b))
        diff = np.abs(np.asarray(a, float)[both] - np.asarray(b, float)[both])
        # value the legacy reader sees for missing pixels (np.array drops the mask)
        raw_fill = np.asarray(a)[np.ma.getmaskarray(a)]
        report["half_hours"].append({
            "t": t,
            "legacy": summary(a),
            "opendap": summary(b),
            "same_mask": same_mask,
            "n_compared": int(both.sum()),
            "n_different": int((diff > 0).sum()),
            "max_abs_diff_K": float(diff.max()) if diff.size else None,
            "legacy_raw_value_under_mask": (sorted(set(raw_fill.tolist()))[:5]
                                            if raw_fill.size else None),
        })

    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"ir_crop_parity_{stamp}.json"
    path.write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))
    print(f"\nReport written to {path}")


if __name__ == "__main__":
    main()
