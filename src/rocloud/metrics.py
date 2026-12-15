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
    sum over clouds of (A_i / A) (r_centroid,i / R), with R the radius of the
    quadrant that strictly contains the cloud centroid (``quadrant_radius``,
    2.3) or the outer radius r_out of the fix (``r_out``, v3: one search radius
    for every cloud, as in Zick and Matyas 2016). Centroids are planar in
    lon/lat; r_centroid uses 111.11 km per degree as in 2.3
    (``planar_degrees``) or the geodesic distance (``geodesic``). Clouds count
    whole, so with ``r_out`` D can exceed 1 when they reach beyond the circle.
``solidity`` (S)
    total cloud area / area of the polygon of four circular arcs with the
    quadrant radii (``arc_polygon_v23``; arcs in degrees or geodesic, following
    ``distance.method``), or / area of the convex hull of all the clouds of the
    fix (``convex_hull``, v3: Zhou and Matyas 2021, the reference of the 2024
    article). The hull is taken in a Lambert azimuthal equal-area projection
    centred on the storm, so its area is exact.

Missing quadrants (``metrics.missing_quadrant_radius``)
    ``zero`` (2.3): a quadrant without cloud has radius 0. ``r_out`` (v3): it
    takes the outer radius of the wind profile, r_out, when the image of the
    fix was processed; fixes without image or north of the latitude cut stay
    missing. Every fix carries ``n_quadrants`` (quadrants with cloud) and
    ``radius_source``, one letter per quadrant NE NW SW SE: ``C`` cloud,
    ``W`` wind profile (r_out), ``0`` empty and not filled, ``-`` missing.
    Rp and A use the filled radii.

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


def fill_missing_quadrants(radii: pd.DataFrame, tracks: pd.DataFrame, errors,
                           cfg: dict):
    """Radii with empty quadrants filled as set by ``missing_quadrant_radius``.

    Returns the radii, ``n_quadrants`` (float, NaN where the fix is missing)
    and ``radius_source`` (one letter per quadrant, see the module docstring).
    """
    r = radii[RADII].to_numpy(dtype=np.float64)
    cloud = r > 0
    processed = ((np.asarray(errors, dtype=object) == "")
                 & (tracks["lat"].to_numpy(dtype=np.float64)
                    <= cfg["quadrants"]["max_fix_lat_deg"])
                 & np.isfinite(tracks["r_out_km"].to_numpy(dtype=np.float64)))
    source = np.where(cloud, "C", np.where(np.isnan(r), "-", "0"))
    if cfg["metrics"].get("missing_quadrant_radius", "zero") == "r_out":
        r_out = tracks["r_out_km"].to_numpy(dtype=np.float64)
        empty = processed[:, None] & ~cloud
        r = np.where(empty, np.round(r_out, 2)[:, None], r)
        source = np.where(empty, "W", source)
    n_quadrants = np.where(processed, cloud.sum(axis=1), np.nan)
    filled = pd.DataFrame(r, columns=RADII, index=radii.index)
    return filled, n_quadrants, ["".join(row) for row in source]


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

    if cfg["metrics"]["dispersion_denominator"] == "r_out":
        r_quad = tracks["r_out_km"].to_numpy(dtype=np.float64)[fix]
    else:
        r = _legacy_radii(radii).to_numpy(dtype=np.float64)
        q = np.empty(len(fix), dtype=int)
        for f in np.unique(fix):
            sel = fix == f
            q[sel] = _containing_quadrant(cx[sel], cy[sel], lon[sel][0], lat[sel][0],
                                          cfg)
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


def convex_hull_area_km2(geoms, lon: float, lat: float) -> float:
    """Area (km²) of the convex hull of ``geoms`` in a Lambert azimuthal
    equal-area projection centred on (lon, lat)."""
    from pyproj import Transformer

    laea = Transformer.from_crs(
        "EPSG:4326", f"+proj=laea +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=km",
        always_xy=True)

    def project(xy):
        return np.column_stack(laea.transform(xy[:, 0], xy[:, 1]))

    parts = shapely.transform(np.asarray(geoms, dtype=object), project)
    return float(shapely.area(shapely.convex_hull(
        shapely.GeometryCollection(list(parts)))))


def solidity(tracks: pd.DataFrame, radii: pd.DataFrame, clouds,
             cfg: dict) -> np.ndarray:
    out = np.full(len(tracks), np.nan)
    if len(clouds) == 0:
        return out
    fix = clouds["fix"].to_numpy()
    cloud_area = pd.Series(clouds["area_km2"].to_numpy(dtype=np.float64),
                           index=fix).groupby(level=0).sum()
    if cfg["metrics"]["solidity_denominator"] == "convex_hull":
        geoms = np.asarray(clouds.geometry, dtype=object)
        for f, a in cloud_area.items():
            hull = convex_hull_area_km2(geoms[fix == f], tracks["lon"].iloc[f],
                                        tracks["lat"].iloc[f])
            out[f] = np.round(a / hull, 2) if hull > 0 else np.nan
        return out
    r = _legacy_radii(radii).to_numpy(dtype=np.float64)
    geodesic = cfg["distance"]["method"] == "geodesic"
    for f, a in cloud_area.items():
        lon, lat = tracks["lon"].iloc[f], tracks["lat"].iloc[f]
        arc = (geodesy.arc_polygon(lon, lat, r[f]) if geodesic else
               arc_polygon(lon, lat, r[f], cfg["distance"]["km_per_deg_radii"]))
        out[f] = np.round(a / geodesic_area_km2([arc])[0], 2)
    return out
