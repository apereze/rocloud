"""Track readers: every source becomes one standard table.

Standard track table (one row per fix, missing values as NaN):

============  ==========================================================
storm_id      e.g. ``AL012010``
storm_name    e.g. ``ALEX`` (``UNNAMED`` when the source has no name)
time          fix time, ``datetime64[ns]`` (UTC, naive)
lat, lon      degrees north / east (west negative)
vmax_ms       maximum sustained wind, m/s
pmin_hpa      minimum central pressure, hPa
r34_km        radius of 34-kt winds, km
r_out_km      outer radius used as search radius, km
============  ==========================================================

Sources: the per-storm and basin files of Pérez-Alarcón et al. (2021, PA21)
read by ROCLOUD 2.3, and IBTrACS v04 netCDF basin files (:func:`read_ibtracs`),
which carry the HURDAT2 records of the NHC under the ``usa_*`` variables and
have no outer radius (``r_out_km`` is NaN: use ``outer_radius.source: w06``).

Replaces ``data_lec`` and ``cambiar_sufijos`` of ROCLOUD 2.3: the hemisphere
letters are parsed in one vectorised step and the date and time columns become
a single timestamp instead of separate day, month, year and hour columns.
"""

from __future__ import annotations

import io
import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from .units import to_ms

STANDARD_COLUMNS = ["storm_id", "storm_name", "time", "lat", "lon", "vmax_ms",
                    "pmin_hpa", "r34_km", "r_out_km"]

# per-storm format of Perez-Alarcon et al. (2021), read by ROCLOUD 2.3
PA21_COLUMNS = ["date", "time", "lat", "lon", "MWS", "CPSL", "ERMWS",
                "R34", "R50", "R64", "R100", "TCOR"]
MISSING = (-9999, 9999)


def parse_coordinate(text: pd.Series) -> pd.Series:
    """``'21.0N' -> 21.0``, ``'93.0W' -> -93.0`` (S and W negative)."""
    text = text.astype(str).str.strip()
    sign = np.where(text.str[-1].isin(["S", "W"]), -1.0, 1.0)
    return pd.Series(sign * text.str.rstrip("NSEW").astype(float), index=text.index)


def read_pa21(path: str | Path, storm_id: str | None = None,
              mws_unit: str = "kmh", storm_name: str = "UNNAMED") -> pd.DataFrame:
    """Read one storm in the PA21 per-storm format (comma separated, 12 columns).

    ``mws_unit`` is the unit of the wind column: km/h in the PA21 files,
    m/s in the 2021-2024 files written by ``2_wind_profile_radii.ipynb``.
    """
    source = path if isinstance(path, io.StringIO) else Path(path)
    raw = pd.read_csv(source, header=None, names=PA21_COLUMNS, dtype=str,
                      skipinitialspace=True, keep_default_na=False)
    raw = raw.apply(lambda col: col.str.strip())

    def number(col):
        values = pd.to_numeric(raw[col].replace("", np.nan), errors="coerce")
        return values.where(~values.isin(MISSING))

    stamp = raw["date"] + raw["time"].str.zfill(4)
    tracks = pd.DataFrame({
        "storm_id": storm_id or Path(str(source)).stem,
        "storm_name": storm_name,
        "time": pd.to_datetime(stamp, format="%Y%m%d%H%M"),
        "lat": parse_coordinate(raw["lat"]),
        "lon": parse_coordinate(raw["lon"]),
        "vmax_ms": to_ms(number("MWS"), mws_unit),
        "pmin_hpa": number("CPSL"),
        "r34_km": number("R34"),
        "r_out_km": number("TCOR"),
    })
    tracks.attrs.update({"source": str(source), "format": "pa21",
                         "mws_unit_in": mws_unit})
    return tracks[STANDARD_COLUMNS]


HEADER = re.compile(r"^\s*([A-Z]{2}\d{6})\s*,\s*([^,]*?)\s*,\s*(\d+)\s*,")


def read_pa21_blocks(path: str | Path, mws_unit: str = "kmh") -> pd.DataFrame:
    """Read a whole basin file of PA21 (``NATL_TCSize_2000-2020.dat``).

    Each storm is a HURDAT2-style header ``AL012010,  ALEX,  32,`` followed by
    that number of rows in the per-storm format of :func:`read_pa21`.
    """
    path = Path(path)
    lines = path.read_text(encoding="ascii").splitlines()
    storms, k = [], 0
    while k < len(lines):
        match = HEADER.match(lines[k])
        if not match:
            k += 1
            continue
        storm_id, name, n = match.group(1), match.group(2), int(match.group(3))
        rows = "\n".join(lines[k + 1:k + 1 + n])
        storms.append(read_pa21(io.StringIO(rows), storm_id=storm_id,
                                mws_unit=mws_unit, storm_name=name))
        k += 1 + n
    tracks = pd.concat(storms, ignore_index=True)
    tracks.attrs.update({"source": str(path), "format": "pa21_blocks"})
    return tracks


IBTRACS_VARIABLES = ["sid", "name", "usa_atcf_id", "time", "usa_lat", "usa_lon",
                     "usa_wind", "usa_pres", "usa_r34", "usa_record"]
NM_TO_KM = 1.852


def _decode(values) -> np.ndarray:
    """Byte strings of netCDF char variables to stripped ``str``."""
    values = np.asarray(values)
    if values.dtype.kind == "S":
        values = np.char.decode(values, "utf-8", errors="ignore")
    return np.char.strip(values.astype(str))


def ibtracs_table(ds, synoptic_only: bool = True) -> pd.DataFrame:
    """Standard track table of the USA (NHC, HURDAT2) records of an IBTrACS
    dataset (dimensions ``storm`` x ``date_time``).

    Rows are the times with a USA position; with ``synoptic_only`` only 00, 06,
    12 and 18 UTC plus the special records of HURDAT2 at other hours (landfall,
    intensity peak; non-empty ``usa_record``), as in the 2.3 database. The
    3-hourly times that IBTrACS interpolates are left out.
    ``storm_id`` is the ATCF identifier (``AL012010``), or the IBTrACS SID where
    there is none; wind from kt to m/s; ``r34_km`` is the mean of the positive
    quadrant radii (nmi to km); ``r_out_km`` is NaN.
    """
    lat = np.asarray(ds["usa_lat"].values, dtype=np.float64)
    time = pd.to_datetime(np.asarray(ds["time"].values).ravel()).round("min")
    time = np.asarray(time).reshape(lat.shape)
    keep = np.isfinite(lat) & ~pd.isna(time)
    if synoptic_only:
        stamp = pd.DatetimeIndex(time.ravel())
        on_hour = np.asarray((stamp.hour % 6 == 0) & (stamp.minute == 0))
        on_hour = on_hour.reshape(lat.shape)
        if "usa_record" in ds:
            on_hour |= _decode(ds["usa_record"].values) != ""
        keep &= on_hour
    storm, step = np.nonzero(keep)

    sid = _decode(ds["sid"].values)
    name = _decode(ds["name"].values) if "name" in ds else np.full(len(sid), "")
    atcf = _decode(ds["usa_atcf_id"].values) if "usa_atcf_id" in ds else None
    ids = []
    for k in range(len(sid)):
        codes = [] if atcf is None else [c for c in atcf[k] if c]
        ids.append(max(set(codes), key=codes.count) if codes else sid[k])
    ids = np.asarray(ids)

    def field(var):
        if var not in ds:
            return np.full(len(storm), np.nan)
        return np.asarray(ds[var].values, dtype=np.float64)[storm, step]

    r34 = (np.asarray(ds["usa_r34"].values, dtype=np.float64)[storm, step]
           if "usa_r34" in ds else np.full((len(storm), 4), np.nan))
    r34 = np.where(r34 > 0, r34, np.nan)
    with np.errstate(invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        r34_km = np.nanmean(r34, axis=1) * NM_TO_KM
    names = np.char.upper(name[storm])
    tracks = pd.DataFrame({
        "storm_id": ids[storm],
        "storm_name": np.where(names == "", "UNNAMED", names),
        "time": pd.to_datetime(time[storm, step]),
        "lat": field("usa_lat"),
        "lon": field("usa_lon"),
        "vmax_ms": to_ms(field("usa_wind"), "kt"),
        "pmin_hpa": field("usa_pres"),
        "r34_km": r34_km,
        "r_out_km": np.nan,
    })
    tracks = tracks.sort_values(["storm_id", "time"], kind="stable")
    return tracks.reset_index(drop=True)


def read_ibtracs(path: str | Path, storms=None, years=None,
                 synoptic_only: bool = True) -> pd.DataFrame:
    """Read an IBTrACS v04 netCDF basin file (``IBTrACS.NA.v04r01.nc``).

    ``storms``: ATCF identifiers or SIDs to keep; ``years``: (first, last) year
    of the first fix. See :func:`ibtracs_table`.
    """
    import xarray as xr

    with xr.open_dataset(path) as ds:
        ds = ds[[v for v in IBTRACS_VARIABLES if v in ds]].load()
    tracks = ibtracs_table(ds, synoptic_only=synoptic_only)
    if storms is not None:
        tracks = tracks[tracks["storm_id"].isin(set(storms))]
    if years is not None:
        first = tracks.groupby("storm_id")["time"].transform("min").dt.year
        tracks = tracks[(first >= years[0]) & (first <= years[1])]
    tracks = tracks.reset_index(drop=True)
    tracks.attrs.update({"source": str(path), "format": "ibtracs"})
    return tracks[STANDARD_COLUMNS]


def select_storms(tracks: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Storms and fixes processed, as set by ``tracks.selection`` (version 3).

    ``box`` (criterion of the 2.3 database): storms with at least
    ``tracks.min_fixes`` fixes inside ``tracks.box`` (lon_min, lon_max, lat_min,
    lat_max, edges included); each track ends before its first fix north of
    ``tracks.cut_after_lat_deg``. ``none``: the tracks as they come.
    """
    opts = cfg["tracks"]
    if opts.get("selection", "none") == "none" or len(tracks) == 0:
        return tracks
    lon0, lon1, lat0, lat1 = opts["box"]
    inside = tracks["lon"].between(lon0, lon1) & tracks["lat"].between(lat0, lat1)
    count = inside.groupby(tracks["storm_id"]).transform("sum")
    north = tracks["lat"] > opts["cut_after_lat_deg"]
    after = north.groupby(tracks["storm_id"]).cummax()
    out = tracks[(count >= opts["min_fixes"]) & ~after].reset_index(drop=True)
    out.attrs.update(tracks.attrs)
    return out


def read_tracks(path: str | Path, mws_unit: str = "kmh") -> pd.DataFrame:
    """IBTrACS netCDF (``.nc``), PA21 basin file (with storm headers) or
    single-storm file, detected."""
    if Path(path).suffix == ".nc":
        return read_ibtracs(path)
    first = next((ln for ln in Path(path).read_text(encoding="ascii").splitlines()
                  if ln.strip()), "")
    if HEADER.match(first):
        return read_pa21_blocks(path, mws_unit=mws_unit)
    return read_pa21(path, mws_unit=mws_unit)
