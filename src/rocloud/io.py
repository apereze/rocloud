"""Output formats and provenance.

``write(result, path, cfg)`` writes the per-fix results of ``run_storm`` in the
format of ``output.format``:

``database``
    the layout of the published database (Mendeley Data, doi:10.17632/5bpzbwhynd.1):
    one file per basin, one block per storm with a HURDAT2-style header
    ``AL012010,               ALEX,     32,`` followed by fixed-width records of
    19 columns (date, time, lat, lon, MWS, CPSL, four ROCLOUD radii, Rp, A, D,
    S, four RPB radii and their mean; RPB is -9999 until its module exists).
    Records are in time order and the header counts the records written;
    ``output.mws`` and ``output.keep_missing_fixes`` choose between the values
    of the published files and those of version 3. With
    ``output.quadrant_columns`` (v3) two columns follow the RPB columns:
    ``n_quadrants`` (quadrants with cloud, width 6) and ``radius_source`` (one
    letter per quadrant NE NW SW SE: C cloud, W wind profile, width 6), so a
    record has 168 characters.
``legacy_v23_dat``
    the per-storm files behind the 2000-2020 database (``800/NA``): tab separated,
    14 columns ``date time lat lon MWS CPSL rne rnw rsw rse Rp A D S``, radii
    with two decimals, missing values -9999, Windows line ends. ``MWS`` is
    written in the unit of the input (``tracks.mws_unit``).
``extension_2025_csv``
    the 2021-2024 files written by the 2025 notebook: comma separated, 16
    columns ``dd mm yy hh lat lon R34 R rne rnw rsw rse Rp A D S``.
``netcdf``
    one variable per result along the ``fix`` dimension, units in the
    attributes, and the provenance in the global attributes: package version,
    git commit, name, SHA-256 and full text of the configuration.

Replaces ``save_df``, ``trim_all_columns`` and ``data_text`` of 2.3, which
re-read the input file to copy its first columns and needed ``applymap``.
"""

from __future__ import annotations

import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr
import yaml

from . import __version__
from .config import REPO_ROOT, config_hash
from .units import KMH_TO_MS, KT_TO_MS, TO_MS

MISSING = -9999
SUFFIX = {"database": ".dat", "legacy_v23_dat": ".dat", "extension_2025_csv": ".csv",
          "netcdf": ".nc"}
BASIN = {"AL": "NA", "EP": "EP", "CP": "EP"}  # basin file of each storm prefix


def _float(x) -> str:
    """Shortest float text, -9999.0 when missing (pandas ``to_csv`` style)."""
    return f"{float(MISSING)}" if pd.isna(x) else str(float(x))


def _radius(x) -> str:
    """``data_text`` of 2.3: two decimals, -9999 when missing."""
    return str(MISSING) if pd.isna(x) else f"{x:.2f}"


def _number(x) -> str:
    """Input-style number: integers without decimals, -9999 when missing."""
    if pd.isna(x):
        return str(MISSING)
    x = round(float(x), 2)
    return str(int(x)) if x.is_integer() else str(x)


def _lines(rows, sep: str, newline: str) -> str:
    return "".join(sep.join(r) + newline for r in rows)


def legacy_v23_text(result: pd.DataFrame, mws_unit: str, newline="\r\n") -> str:
    mws = result["vmax_ms"] / TO_MS[mws_unit]
    rows = []
    for (_, r), w in zip(result.iterrows(), mws, strict=True):
        rows.append([
            r["time"].strftime("%Y%m%d"), r["time"].strftime("%H%M"),
            _float(r["lat"]), _float(r["lon"]),
            str(MISSING) if pd.isna(w) else str(round(float(w), 2)),
            _number(r["pmin_hpa"]),
            _radius(r["r_ne"]), _radius(r["r_nw"]), _radius(r["r_sw"]),
            _radius(r["r_se"]),
            _float(r["r_mean"]), _float(r["asymmetry"]), _float(r["dispersion"]),
            _float(r["solidity"]),
        ])
    return _lines(rows, "\t", newline)


def extension_2025_text(result: pd.DataFrame, newline="\r\n") -> str:
    rows = []
    for _, r in result.iterrows():
        t = r["time"]
        rows.append([str(t.day), str(t.month), str(t.year), str(t.hour),
                     _float(r["lat"]), _float(r["lon"]), _float(r["r34_km"]),
                     _float(r["r_out_km"])]
                    + [_float(r[c]) for c in ("r_ne", "r_nw", "r_sw", "r_se",
                                              "r_mean", "asymmetry", "dispersion",
                                              "solidity")])
    return _lines(rows, ",", newline)


def _mws_database(vmax_ms, mode: str) -> int:
    """MWS of the database: integer knots (v3) or truncated km/h (published)."""
    if pd.isna(vmax_ms):
        return MISSING
    if mode == "kmh_truncated":
        return int(round(vmax_ms / KMH_TO_MS, 2))  # round first: 74.0, not 73.99..
    return int(np.floor(vmax_ms / KT_TO_MS + 0.5))


def _f(x, width: int) -> str:
    """Two decimals right-aligned; -9999.00 when missing, or -9999 in the
    6-character columns of A, D and S, where -9999.00 does not fit."""
    if pd.isna(x):
        return f"{float(MISSING):{width}.2f}" if width >= 8 else f"{MISSING:{width}d}"
    return f"{float(x):{width}.2f}"


def _i(x, width: int) -> str:
    return f"{MISSING if pd.isna(x) else int(round(float(x))):{width}d}"


RPB_COLUMNS = ["rpb_ne", "rpb_nw", "rpb_sw", "rpb_se", "rpb_mean"]


def database_record(r, mws_mode: str, quadrant_columns: bool = False) -> str:
    """One fixed-width record of the database (156 characters, 168 with the
    quadrant columns)."""
    t = r["time"]
    extra = ""
    if quadrant_columns:
        source = r.get("radius_source")
        extra = (_i(r.get("n_quadrants"), 6)
                 + f"{source if isinstance(source, str) else '----':>6}")
    return (f"{t:%Y%m%d}  {t:%H%M}"
            + f"{float(MISSING) if pd.isna(r['lat']) else r['lat']:7.1f}"
            + f"{float(MISSING) if pd.isna(r['lon']) else r['lon']:7.1f}"
            + f"{_mws_database(r['vmax_ms'], mws_mode):4d}"
            + _i(r["pmin_hpa"], 6)
            + "".join(_f(r[c], 10) for c in ("r_ne", "r_nw", "r_sw", "r_se", "r_mean"))
            + "".join(_f(r[c], 6) for c in ("asymmetry", "dispersion", "solidity"))
            + "".join(_f(r.get(c), 10) for c in RPB_COLUMNS)  # -9999 if absent
            + extra)


def database_header(storm_id: str, name: str, n: int) -> str:
    """HURDAT2-style storm header: ``AL012010,               ALEX,     32,``."""
    return f"{storm_id},{name:>19},{n:>7},"


def database_text(results, cfg: dict, newline: str = "\r\n") -> str:
    """Blocks of the given storms (one result table per storm)."""
    out = []
    for result in results:
        rows = result.sort_values("time", kind="stable")
        if not cfg["output"]["keep_missing_fixes"]:
            rows = rows[rows["r_ne"].notna()]  # as published: fixes with radii only
        if rows.empty:
            continue
        out.append(database_header(rows["storm_id"].iloc[0],
                                   rows["storm_name"].iloc[0], len(rows)))
        extra = cfg["output"].get("quadrant_columns", False)
        out.extend(database_record(r, cfg["output"]["mws"], extra)
                   for _, r in rows.iterrows())
    return "".join(line + newline for line in out)


DATABASE_FIELDS = [("r_ne", 38, 48), ("r_nw", 48, 58), ("r_sw", 58, 68),
                   ("r_se", 68, 78), ("r_mean", 78, 88), ("asymmetry", 88, 94),
                   ("dispersion", 94, 100), ("solidity", 100, 106),
                   ("rpb_ne", 106, 116), ("rpb_nw", 116, 126), ("rpb_sw", 126, 136),
                   ("rpb_se", 136, 146), ("rpb_mean", 146, 156)]
_HEADER = re.compile(r"^\s*([A-Z]{2}\d{6})\s*,\s*([^,]*?)\s*,\s*(\d+)\s*,")


def read_database(path) -> pd.DataFrame:
    """Read a basin file of the database (published 2.3 or version 3): one row
    per record with ``storm_id``, ``storm_name``, ``time``, ``lat``, ``lon`` and
    the ROCLOUD columns; -9999 as NaN. Fixed-width, so the columns do not
    depend on separators."""
    rows, storm, name = [], None, None
    for line in Path(path).read_text(encoding="ascii").splitlines():
        line = line.rstrip("\r")
        match = _HEADER.match(line)
        if match:
            storm, name = match.group(1), match.group(2)
            continue
        if len(line) < 156 or storm is None:
            continue
        row = {"storm_id": storm, "storm_name": name,
               "time": pd.to_datetime(line[0:8] + line[10:14], format="%Y%m%d%H%M"),
               "lat": float(line[14:21]), "lon": float(line[21:28])}
        row.update({k: float(line[a:b]) for k, a, b in DATABASE_FIELDS})
        rows.append(row)
    table = pd.DataFrame(rows)
    return table.replace(float(MISSING), np.nan)


def write_database(results, out_dir: Path, cfg: dict) -> list[Path]:
    """One ``<basin>_TCSize_<first>_<last>.dat`` per basin (AL -> NA, EP/CP -> EP)."""
    by_basin: dict[str, list] = {}
    for result in results:
        basin = BASIN.get(str(result["storm_id"].iloc[0])[:2], "XX")
        by_basin.setdefault(basin, []).append(result)
    written = []
    for basin, storms in sorted(by_basin.items()):
        years = pd.concat([r["time"] for r in storms]).dt.year
        text = database_text(storms, cfg)
        if not text:  # no storm with records in this basin
            continue
        path = Path(out_dir) / f"{basin}_TCSize_{years.min()}_{years.max()}.dat"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("ascii"))
        written.append(path)
    return written


def git_commit() -> str:
    """Commit of the working tree, with ``-dirty`` if it has local changes."""
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT,
                              capture_output=True, text=True, check=True).stdout
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                               cwd=REPO_ROOT, capture_output=True, text=True,
                               check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return head.strip() + ("-dirty" if dirty.strip() else "")


def provenance(cfg: dict) -> dict:
    return {
        "rocloud_version": __version__,
        "git_commit": git_commit(),
        "config_name": cfg.get("name", ""),
        "config_sha256": config_hash(cfg),
        "config_yaml": yaml.safe_dump(cfg, sort_keys=True),
        "created": f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}",
    }


UNITS = {"lat": "degrees_north", "lon": "degrees_east", "vmax_ms": "m s-1",
         "pmin_hpa": "hPa", "r34_km": "km", "r_out_km": "km", "r_ne": "km",
         "r_nw": "km", "r_sw": "km", "r_se": "km", "r_mean": "km",
         "asymmetry": "1", "dispersion": "1", "solidity": "1", "n_clouds": "1",
         "n_edge_clouds": "1", "n_quadrants": "1",
         "rpb_ne": "km", "rpb_nw": "km", "rpb_sw": "km", "rpb_se": "km",
         "rpb_mean": "km"}


def to_dataset(result: pd.DataFrame, cfg: dict) -> xr.Dataset:
    variables = {name: ("fix", result[name].to_numpy(dtype=np.float64),
                        {"units": unit}) for name, unit in UNITS.items()
                 if name in result}
    ds = xr.Dataset(variables, coords={"fix": np.arange(len(result)),
                                       "time": ("fix", result["time"].to_numpy())})
    ds["error"] = ("fix", result["error"].astype(str).to_numpy())
    if "radius_source" in result:
        ds["radius_source"] = ("fix", result["radius_source"].astype(str).to_numpy(),
                               {"flag_meanings": "C cloud, W wind profile (r_out), "
                                "0 empty, - missing; quadrants NE NW SW SE"})
    ds.attrs.update({"title": "ROCLOUD outer cloud radius of tropical cyclones",
                     "storm_id": str(result["storm_id"].iloc[0])})
    ds.attrs.update(provenance(cfg))
    return ds


def write(result: pd.DataFrame, path: Path, cfg: dict) -> Path:
    """Write ``result`` in ``cfg["output"]["format"]``; returns the file path."""
    fmt = cfg["output"]["format"]
    if fmt == "database":
        raise ValueError("the database format is written per basin: use write_database")
    path = Path(path).with_suffix(SUFFIX[fmt])
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "legacy_v23_dat":
        text = legacy_v23_text(result, cfg["tracks"]["mws_unit"])
    elif fmt == "extension_2025_csv":
        text = extension_2025_text(result)
    else:
        enc = {v: {"_FillValue": float(MISSING)} for v in UNITS if v in result}
        to_dataset(result, cfg).to_netcdf(path, encoding=enc)
        return path
    path.write_bytes(text.encode("ascii"))
    return path
