"""Removal of ITCZ clouds near the storm (``rectificacion`` of ROCLOUD 2.3).

Clouds in the band from the equator to ``itcz.lat_max_deg`` are taken as ITCZ
convection, except inside a square "notch" around the storm:

- if the search circle touches the band, the mask is the band minus the
  square of half side r (in degrees) below the storm (a castle shape);
- if the storm is north of the band and the circle does not touch it, 2.3 still
  removes the band raised by 0.1° plus a column up to ``lat - r`` below the
  storm (15.1°N in 2.3), which truncates clouds south of the circle even though
  there is no ITCZ to remove; ``itcz.north_branch: false`` (version 3) removes
  nothing in that case;
- otherwise nothing is removed.

This reproduces ``geopandas.overlay(clouds, mask, how="difference")`` of 2.3,
including two steps that were implicit there:

- ``make_valid=True`` (default of ``overlay``): every invalid polygon of the fix
  (contours that touch or cross themselves after rounding to 0.01°) is repaired
  with ``buffer(0)`` before the difference, also those that do not touch the mask;
- ``keep_geom_type``: polygonal parts of geometry collections are merged, other
  results and empty ones are dropped.

Each cloud that intersects the mask is replaced by its difference with it.
"""

from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import MultiPolygon, Polygon

POLYGONAL = (Polygon, MultiPolygon)


def band(cfg: dict, top: float) -> Polygon:
    lon0, lon1 = cfg["itcz"]["lon_range"]
    return Polygon([(lon0, 0), (lon0, top), (lon1, top), (lon1, 0)])


def _extent(r):
    """(west, east, south) half sizes of the notch; a number means all equal."""
    return (r, r, r) if np.isscalar(r) else tuple(r)


def castle(lon: float, lat: float, r, top: float, cfg: dict) -> Polygon:
    """Band up to ``top`` with the notch of the storm (vertex order of 2.3).

    ``r`` is the half side of the square notch in degrees (2.3) or the extent
    (west, east, south) of a geodesic search circle.
    """
    lon0, lon1 = cfg["itcz"]["lon_range"]
    west, east, south = _extent(r)
    return Polygon([(lon0, 0), (lon0, top), (lon - west, top),
                    (lon - west, lat - south), (lon + east, lat - south),
                    (lon + east, top), (lon1, top), (lon1, 0)])


def itcz_mask(lon: float, lat: float, r: float, circle: Polygon,
              cfg: dict) -> Polygon | None:
    """Area whose clouds are removed, or None when nothing is removed."""
    top = cfg["itcz"]["lat_max_deg"]
    if band(cfg, top).intersects(circle):
        return castle(lon, lat, r, top, cfg)
    if lat > top and cfg["itcz"].get("north_branch", True):
        return castle(lon, lat, r, top + 0.1, cfg)
    return None


def _polygonal(geom):
    """Polygonal part of a difference (``keep_geom_type`` of geopandas)."""
    if geom.is_empty:
        return None
    if isinstance(geom, POLYGONAL):
        return geom
    parts = [g for g in getattr(geom, "geoms", []) if isinstance(g, POLYGONAL)]
    return shapely.union_all(parts) if parts else None


def cut(geoms, lon: float, lat: float, r: float, circle: Polygon, cfg: dict):
    """Cloud polygons after removing the ITCZ (array of geometries)."""
    if not cfg["itcz"]["enabled"]:
        return geoms
    mask = itcz_mask(lon, lat, r, circle, cfg)
    if mask is None:
        return geoms
    # overlay(make_valid=True) repairs invalid inputs of both sides first
    geoms = [g if g.is_valid else g.buffer(0) for g in geoms]
    if not mask.is_valid:
        mask = mask.buffer(0)
    out = []
    for geom in geoms:
        if geom.intersects(mask):
            geom = geom.difference(mask)
        geom = _polygonal(geom)
        if geom is None:
            continue
        out.append(geom)
    return np.array(out, dtype=object)
