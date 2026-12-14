"""Radius of the precipitation band (RPB) of one fix (``RORB.py`` of 2.3, V8).

The RPB of a quadrant is the distance from the storm centre to the farthest
vertex of the rain regions (mean IMERG rate >= ``rpb.threshold_mm_h``, 2.5 mm/h)
that touch the area of the ROCLOUD radii of the same fix (the polygon of four
arcs with the ROCLOUD quadrant radii): the RPB describes how the moderate rain
is spread inside the cloud extent. As in 2.3, the contours of the rain mask
need more than 20 points (``rpb.min_contour_points``), there is no area filter,
the ITCZ is removed with a castle sized by the ROCLOUD mean radius, a quadrant
without rain has radius 0 and the mean is that of the positive radii. Version 3
applies the same options as ROCLOUD: ITCZ band and cut on the pixels
(``itcz``), geodesic arcs and distances (``distance.method``), quadrants by
azimuth (``quadrants.method``).
"""

from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import Polygon

from . import geodesy, itcz, metrics, segmentation
from .radii import quadrant_radii

COLUMNS = ["rpb_ne", "rpb_nw", "rpb_sw", "rpb_se", "rpb_mean"]


def arc_area(lon: float, lat: float, radii, cfg: dict) -> Polygon:
    """Polygon of four arcs with the ROCLOUD radii (NE, NW, SW, SE, km)."""
    if cfg["distance"]["method"] == "geodesic":
        return geodesy.arc_polygon(lon, lat, radii)
    return metrics.arc_polygon(lon, lat, radii, cfg["distance"]["km_per_deg_radii"])


def rain_polygons(rain, grid_lat, grid_lon, lon: float, lat: float, radii,
                  r_mean: float, cfg: dict) -> np.ndarray:
    """Rain regions of the window that touch the ROCLOUD area of the fix."""
    rain = np.array(rain, dtype=bool, copy=True)
    if cfg["itcz"]["enabled"] and np.isfinite(r_mean):
        circle, extent = segmentation.search_circle(lon, lat, r_mean, cfg)
        area = itcz.itcz_mask(lon, lat, extent, circle, cfg)
        if area is not None:
            rain &= ~segmentation.pixels_inside(area, grid_lon, grid_lat)
    contours = segmentation.find_contours(rain, cfg["rpb"]["min_contour_points"])
    geoms = np.array([Polygon(segmentation.pixel_to_lonlat(c, cfg, grid_lat, grid_lon))
                      for c in contours], dtype=object)
    if len(geoms) == 0:
        return geoms
    return geoms[shapely.intersects(geoms, arc_area(lon, lat, radii, cfg))]


def rpb_radii(rain, grid_lat, grid_lon, lon: float, lat: float, radii, r_mean: float,
              cfg: dict) -> np.ndarray:
    """RPB NE, NW, SW, SE and mean (km); NaN when no rain region qualifies."""
    geoms = rain_polygons(rain, grid_lat, grid_lon, lon, lat, radii, r_mean, cfg)
    r = quadrant_radii(geoms, lon, lat, cfg)
    positive = r[r > 0]
    mean = np.round(positive.mean(), 2) if positive.size else np.nan
    return np.append(r, mean)
