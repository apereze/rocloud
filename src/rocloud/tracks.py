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

Replaces ``data_lec`` and ``cambiar_sufijos`` of ROCLOUD 2.3: the hemisphere
letters are parsed in one vectorised step and the date and time columns become
a single timestamp instead of separate day, month, year and hour columns.
"""

from __future__ import annotations

import io
import re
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


def read_tracks(path: str | Path, mws_unit: str = "kmh") -> pd.DataFrame:
    """PA21 basin file (with storm headers) or single-storm file, detected."""
    first = next((ln for ln in Path(path).read_text(encoding="ascii").splitlines()
                  if ln.strip()), "")
    if HEADER.match(first):
        return read_pa21_blocks(path, mws_unit=mws_unit)
    return read_pa21(path, mws_unit=mws_unit)
