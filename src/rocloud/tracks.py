"""Track readers: every source becomes one standard table.

Standard track table (one row per fix, missing values as NaN):

============  ==========================================================
storm_id      e.g. ``AL012010``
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

from pathlib import Path

import numpy as np
import pandas as pd

from .units import to_ms

STANDARD_COLUMNS = ["storm_id", "time", "lat", "lon", "vmax_ms", "pmin_hpa",
                    "r34_km", "r_out_km"]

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
              mws_unit: str = "kmh") -> pd.DataFrame:
    """Read one storm in the PA21 per-storm format (comma separated, 12 columns).

    ``mws_unit`` is the unit of the wind column: km/h in the PA21 files,
    m/s in the 2021-2024 files written by ``2_wind_profile_radii.ipynb``.
    """
    path = Path(path)
    raw = pd.read_csv(path, header=None, names=PA21_COLUMNS, dtype=str,
                      skipinitialspace=True, keep_default_na=False)
    raw = raw.apply(lambda col: col.str.strip())

    def number(col):
        values = pd.to_numeric(raw[col].replace("", np.nan), errors="coerce")
        return values.where(~values.isin(MISSING))

    stamp = raw["date"] + raw["time"].str.zfill(4)
    tracks = pd.DataFrame({
        "storm_id": storm_id or path.stem,
        "time": pd.to_datetime(stamp, format="%Y%m%d%H%M"),
        "lat": parse_coordinate(raw["lat"]),
        "lon": parse_coordinate(raw["lon"]),
        "vmax_ms": to_ms(number("MWS"), mws_unit),
        "pmin_hpa": number("CPSL"),
        "r34_km": number("R34"),
        "r_out_km": number("TCOR"),
    })
    tracks.attrs.update({"source": str(path), "format": "pa21",
                         "mws_unit_in": mws_unit})
    return tracks[STANDARD_COLUMNS]
