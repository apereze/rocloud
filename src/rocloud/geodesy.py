"""Distances, circles and arcs on the WGS84 ellipsoid (``distance.method: geodesic``).

ROCLOUD 2.3 measured every distance as sqrt(dlon² + dlat²) × 111.1 km, which
overstates zonal distances by about 1/cos(latitude) (10 % at 25°N), and built
the search circle and the solidity arcs in degrees. These helpers do the same
operations with geodesics (``pyproj.Geod``, WGS84). Angles follow the sampling
of 2.3 (steps of 0.01 rad, counted from east, counter-clockwise) so that only
the metric changes.
"""

from __future__ import annotations

import numpy as np
from pyproj import Geod
from shapely.geometry import Polygon

GEOD = Geod(ellps="WGS84")


def distance_km(lon0, lat0, lon, lat) -> np.ndarray:
    """Geodesic distance (km) from (lon0, lat0) to each point (lon, lat)."""
    lon, lat = np.atleast_1d(lon).astype(float), np.atleast_1d(lat).astype(float)
    lon0 = np.array(np.broadcast_to(np.asarray(lon0, dtype=float), lon.shape))
    lat0 = np.array(np.broadcast_to(np.asarray(lat0, dtype=float), lat.shape))
    _, _, metres = GEOD.inv(lon0, lat0, lon, lat)
    return np.asarray(metres) / 1000.0


def azimuth_deg(lon0, lat0, lon, lat) -> np.ndarray:
    """Geodesic forward azimuth (degrees, 0 = north, clockwise, in [0, 360))
    from (lon0, lat0) to each point (lon, lat)."""
    lon, lat = np.atleast_1d(lon).astype(float), np.atleast_1d(lat).astype(float)
    lon0 = np.array(np.broadcast_to(np.asarray(lon0, dtype=float), lon.shape))
    lat0 = np.array(np.broadcast_to(np.asarray(lat0, dtype=float), lat.shape))
    az, _, _ = GEOD.inv(lon0, lat0, lon, lat)
    return np.mod(np.asarray(az), 360.0)


def _points(lon: float, lat: float, math_angle, r_km):
    """Points at r_km from the centre along math angles (east = 0, ccw)."""
    az = 90.0 - np.degrees(math_angle)  # to azimuth: north = 0, clockwise
    n = np.size(math_angle)
    x, y, _ = GEOD.fwd(np.full(n, lon), np.full(n, lat), az,
                       np.full(n, float(r_km) * 1000.0))
    return np.asarray(x), np.asarray(y)


def circle(lon: float, lat: float, r_km: float) -> Polygon:
    """Geodesic circle with the 629 directions of the 2.3 circle."""
    x, y = _points(lon, lat, np.arange(0, np.pi * 2, 0.01), r_km)
    return Polygon(list(zip(x, y, strict=True)))


def arc_polygon(lon: float, lat: float, r_km) -> Polygon:
    """Four geodesic arcs with the quadrant radii NE, NW, SW, SE (km)."""
    ang = [np.arange(0, np.pi / 2, 0.01), np.arange(np.pi / 2, np.pi, 0.01),
           np.arange(np.pi, (3 / 2) * np.pi, 0.01),
           np.arange((3 / 2) * np.pi, 2 * np.pi, 0.01)]
    xs, ys = zip(*(_points(lon, lat, a, r) for a, r in zip(ang, r_km, strict=True)),
                 strict=True)
    return Polygon(list(zip(np.concatenate(xs), np.concatenate(ys), strict=True)))


def area_km2(geoms) -> np.ndarray:
    """Area on the WGS84 ellipsoid, km²."""
    return np.array([abs(GEOD.geometry_area_perimeter(g)[0]) / 1e6 for g in geoms],
                    dtype=np.float64)
