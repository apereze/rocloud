"""Mean radius and shape metrics of a storm (ROCLOUD 2.3 definitions).

All functions take the per-fix radii (columns ``r_ne, r_nw, r_sw, r_se``, NaN
where not computed) and, for D and S, the cloud polygons of the whole storm
(``fix``, ``area_km2``, ``geometry``). Results are rounded to 0.01.

``mean_radius`` (Rp)
    mean of the quadrant radii greater than 0.
``asymmetry`` (A)
    (Rmax - Rmin) / Rmax. ``all`` uses the four radii, so one empty quadrant
    gives A = 1 (known issue 4); ``valid`` (v3) uses radii > 0 and needs two.
``dispersion`` (D)
    sum over clouds of (A_i / A) (r_centroid,i / R_q), with R_q the radius of
    the quadrant that strictly contains the cloud centroid (``quadrant_radius``,
    2.3) or the outer radius (``r_out``, v3). Centroids are planar in lon/lat;
    r_centroid uses 111.11 km per degree as in 2.3 (``planar_degrees``) or the
    geodesic distance (``geodesic``).
``solidity`` (S)
    total cloud area / geodesic area of the polygon of four circular arcs with
    the quadrant radii (``arc_polygon_v23``); arcs in degrees (2.3) or geodesic
    arcs, following ``distance.method``.

In ``legacy_v23`` the radii of fixes without radii enter A, D and S as -9999,
which is what 2.3 computed with (A = -0.0, D and S meaningless north of 35°N);
version 3 leaves them NaN. Group sums use pandas, which applies the same
compensated summation as in 2.3.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import Polygon

from . import geodesy
from .segmentation import geodesic_area_km2

MISSING = -9999.0
RADII = ["r_ne", "r_nw", "r_sw", "r_se"]


def _legacy_radii(radii: pd.DataFrame) -> pd.DataFrame:
    return radii[RADII].fillna(MISSING)


def mean_radius(radii: pd.DataFrame) -> np.ndarray:
    """Rp: mean of positive radii, summed in the order NE, NW, SE, SW of 2.3."""
    values = radii[["r_ne", "r_nw", "r_se", "r_sw"]].to_numpy(dtype=np.float64)
    out = np.full(len(values), np.nan)
    for i, row in enumerate(values):
        positive = row[row > 0]
        if positive.size:
            out[i] = positive.sum() / positive.size
    return np.round(out, 2)


def asymmetry(radii: pd.DataFrame, cfg: dict) -> np.ndarray:
    mode = cfg["metrics"]["asymmetry_quadrants"]
    if mode == "all":
        r = _legacy_radii(radii).to_numpy(dtype=np.float64)
        rmax, rmin = r.max(axis=1), r.min(axis=1)
    else:  # valid quadrants only (v3)
        r = radii[RADII].to_numpy(dtype=np.float64)
        r = np.where(r > 0, r, np.nan)
        enough = np.sum(~np.isnan(r), axis=1) >= 2
        rmax, rmin = np.full(len(r), np.nan), np.full(len(r), np.nan)
        rmax[enough] = np.nanmax(r[enough], axis=1)
        rmin[enough] = np.nanmin(r[enough], axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.round((rmax - rmin) / rmax, 2)


def _containing_quadrant(cx, cy, lon, lat, cfg):
    """Index (0 NE, 1 NW, 2 SW, 3 SE) of the box that strictly contains each
    centroid, first match in that order; -1 if none (``cuad`` of 2.3)."""
    lon0, lon1 = cfg["quadrants"]["lon_range"]
    lat0, lat1 = cfg["quadrants"]["lat_range"]
    north, south = (cy > lat) & (cy < lat1), (cy < lat) & (cy > lat0)
    east, west = (cx > lon) & (cx < lon1), (cx < lon) & (cx > lon0)
    q = np.full(len(cx), -1)
    for k, m in reversed(list(enumerate([east & north, west & north,
                                         west & south, east & south]))):
        q[m] = k
    return q


def dispersion(tracks: pd.DataFrame, radii: pd.DataFrame, clouds,
               cfg: dict) -> np.ndarray:
    out = np.full(len(tracks), np.nan)
    if len(clouds) == 0:
        return out
    if cfg["metrics"]["dispersion_denominator"] != "quadrant_radius":
        raise NotImplementedError("D over r_out arrives in 3.0.0")
    fix = clouds["fix"].to_numpy()
    area = clouds["area_km2"].to_numpy(dtype=np.float64)
    cent = shapely.centroid(np.asarray(clouds.geometry, dtype=object))
    cx, cy = shapely.get_x(cent), shapely.get_y(cent)
    lon = tracks["lon"].to_numpy(dtype=np.float64)[fix]
    lat = tracks["lat"].to_numpy(dtype=np.float64)[fix]
    if cfg["distance"]["method"] == "geodesic":
        r_cent = geodesy.distance_km(lon, lat, cx, cy)
    else:
        dx, dy = lon - cx, lat - cy
        r_cent = np.sqrt(dx * dx + dy * dy) * cfg["distance"]["km_per_deg_dispersion"]

    r = _legacy_radii(radii).to_numpy(dtype=np.float64)
    q = np.empty(len(fix), dtype=int)
    for f in np.unique(fix):
        sel = fix == f
        q[sel] = _containing_quadrant(cx[sel], cy[sel], lon[sel][0], lat[sel][0], cfg)
    r_quad = np.where(q >= 0, r[fix, np.clip(q, 0, 3)], np.nan)

    table = pd.DataFrame({"fix": fix, "area": area})
    total = table.groupby("fix")["area"].transform("sum").to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        table["term"] = (r_cent / r_quad) * (area / total)
    d = table.groupby("fix")["term"].sum()
    out[d.index.to_numpy()] = np.round(d.to_numpy(), 2)
    return out


def arc_polygon(lon: float, lat: float, r_km, km_per_deg: float) -> Polygon:
    """Four circular arcs with the quadrant radii (``ctfield`` and ``polyarc``)."""
    ang = [np.arange(0, np.pi / 2, 0.01), np.arange(np.pi / 2, np.pi, 0.01),
           np.arange(np.pi, (3 / 2) * np.pi, 0.01),
           np.arange((3 / 2) * np.pi, 2 * np.pi, 0.01)]
    xs, ys = [], []
    for a, r in zip(ang, r_km, strict=True):
        r = r / km_per_deg
        xs.append(r * np.cos(a) + lon)
        ys.append(r * np.sin(a) + lat)
    return Polygon(list(zip(np.concatenate(xs), np.concatenate(ys), strict=True)))


def solidity(tracks: pd.DataFrame, radii: pd.DataFrame, clouds,
             cfg: dict) -> np.ndarray:
    out = np.full(len(tracks), np.nan)
    if len(clouds) == 0:
        return out
    if cfg["metrics"]["solidity_denominator"] != "arc_polygon_v23":
        raise NotImplementedError("convex-hull solidity arrives in 3.0.0")
    r = _legacy_radii(radii).to_numpy(dtype=np.float64)
    geodesic = cfg["distance"]["method"] == "geodesic"
    cloud_area = pd.Series(clouds["area_km2"].to_numpy(dtype=np.float64),
                           index=clouds["fix"].to_numpy()).groupby(level=0).sum()
    for f, a in cloud_area.items():
        lon, lat = tracks["lon"].iloc[f], tracks["lat"].iloc[f]
        arc = (geodesy.arc_polygon(lon, lat, r[f]) if geodesic else
               arc_polygon(lon, lat, r[f], cfg["distance"]["km_per_deg_radii"]))
        out[f] = np.round(a / geodesic_area_km2([arc])[0], 2)
    return out
