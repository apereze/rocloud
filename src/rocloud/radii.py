"""Quadrant radii of one fix (``calculo_radios`` of ROCLOUD 2.3).

The radius of a quadrant is the distance from the storm centre to the farthest
exterior vertex of the cloud polygons that lies inside the quadrant box:

======  ===================================================
NE      lon <= x <= lon_max (-10),  lat <= y <= lat_max (40)
NW      lon_min (-130) <= x <= lon, lat <= y <= lat_max
SW      lon_min <= x <= lon,        lat_min (0) <= y <= lat
SE      lon <= x <= lon_max,        lat_min <= y <= lat
======  ===================================================

Boxes include their edges, so a vertex on the meridian or parallel of the
centre counts in both quadrants, as ``geopandas.overlay`` did. With
``quadrants.method: azimuth`` (version 3) a vertex belongs to the quadrant of
its geodesic azimuth from the centre (NE [0, 90), SE [90, 180), SW [180, 270),
NW [270, 360) degrees), with no box limits: no vertex counts twice, and a
vertex that crosses the parallel or meridian of the centre still moves between
quadrants but the boxes no longer cut the domain at 130-10W, 0-40N. A quadrant with
no vertex has radius 0; a fix north of ``quadrants.max_fix_lat_deg`` or without
clouds has no radii (NaN; -9999 in the 2.3 files).

Replaced from 2.3: converting every polygon to a MultiPoint with a row lookup
(``multipoint``), four ``geopandas.overlay`` calls per fix (``inters``) and
``GeoDataFrame.explode`` are now one vectorised selection of vertex
coordinates. Distances follow ``distance.method``: ``planar_degrees`` is the
2.3 formula sqrt(dlon² + dlat²) × 111.1 km; ``geodesic`` is the WGS84 geodesic
distance. Both rounded to 0.01 km. The quadrant boxes are the same in both.
"""

from __future__ import annotations

import numpy as np
import shapely

from . import geodesy

QUADRANTS = ("ne", "nw", "sw", "se")


def exterior_vertices(geoms) -> np.ndarray:
    """(n, 2) lon/lat of the exterior rings of all polygons (holes ignored)."""
    parts = shapely.get_parts(np.asarray(geoms, dtype=object))
    return shapely.get_coordinates(shapely.get_exterior_ring(parts))


def distances_km(lon: float, lat: float, x, y, cfg: dict) -> np.ndarray:
    """Distance (km) from the centre to points, as set by ``distance.method``."""
    if cfg["distance"]["method"] == "geodesic":
        return geodesy.distance_km(lon, lat, x, y)
    dx, dy = x - lon, y - lat
    return np.sqrt(dx * dx + dy * dy) * cfg["distance"]["km_per_deg_radii"]


def quadrant_masks(x, y, lon: float, lat: float, cfg: dict) -> dict:
    if cfg["quadrants"]["method"] == "azimuth":
        az = geodesy.azimuth_deg(lon, lat, x, y)
        return {"ne": az < 90.0, "nw": az >= 270.0,
                "sw": (az >= 180.0) & (az < 270.0), "se": (az >= 90.0) & (az < 180.0)}
    lon0, lon1 = cfg["quadrants"]["lon_range"]
    lat0, lat1 = cfg["quadrants"]["lat_range"]
    north, south = (y >= lat) & (y <= lat1), (y <= lat) & (y >= lat0)
    east, west = (x >= lon) & (x <= lon1), (x <= lon) & (x >= lon0)
    return {"ne": east & north, "nw": west & north,
            "sw": west & south, "se": east & south}


def quadrant_radii(geoms, lon: float, lat: float, cfg: dict) -> np.ndarray:
    """Radii (km) in the order NE, NW, SW, SE; NaN when not computed."""
    if lat > cfg["quadrants"]["max_fix_lat_deg"] or len(geoms) == 0:
        return np.full(4, np.nan)
    xy = exterior_vertices(geoms)
    x, y = xy[:, 0], xy[:, 1]
    dist = distances_km(lon, lat, x, y, cfg)
    masks = quadrant_masks(x, y, lon, lat, cfg)
    return np.array([np.round(dist[masks[q]].max(), 2) if masks[q].any() else 0.0
                     for q in QUADRANTS])
