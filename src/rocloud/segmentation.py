"""Cloud objects of one fix: threshold, contours, polygons and area filter.

``cloud_polygons(tb, lon, lat, r_out_km, cfg)`` turns the IR image of a fix
into the cloud polygons that ROCLOUD measures, in the order of ROCLOUD 2.3
(``process_imagen`` and ``cal_pol``):

1. cloud mask: Tb - 273.15 <= threshold (°C), missing pixels as background;
2. external contours of the mask with OpenCV (at least ``min_contour_points``);
3. contour pixels to longitude/latitude (``ir.grid``) and polygons;
4. polygons that intersect the search circle of radius ``r_out``;
5. ITCZ cut (``rocloud.itcz``), split of multipolygons, intersection test again;
6. geodesic area (WGS84) and polygons of at least ``min_area_km2``.

OpenCV is kept on purpose: another contour tracer would move the vertices and
therefore the radii.
"""

from __future__ import annotations

import cv2
import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import Polygon

from . import geodesy, itcz

KELVIN = np.float32(273.15)


def cloud_mask(tb, threshold_c: float, drop_coldest_when_complete: bool):
    """Boolean mask of cloud pixels (``correc`` + ``bina`` of 2.3).

    ``tb`` is the brightness temperature in K with NaN where missing. The
    difference with 273.15 is taken in float32 as 2.3 did. With
    ``drop_coldest_when_complete`` an image without missing pixels loses its
    coldest pixels (known issue 9 of 2.3).
    """
    tc = np.asarray(tb, dtype=np.float32) - KELVIN
    valid = ~np.isnan(tc)
    with np.errstate(invalid="ignore"):
        mask = valid & ~(tc > np.float32(threshold_c))
    if drop_coldest_when_complete and valid.all():
        mask &= tc != tc.min()
    return mask


def find_contours(mask, min_points: int) -> list:
    """External contours as (n, 2) float arrays of pixel (column, row)."""
    found = cv2.findContours(mask.astype(np.uint8) * 255, cv2.RETR_EXTERNAL,
                             cv2.CHAIN_APPROX_SIMPLE)[-2]
    return [c.reshape(-1, 2).astype(np.float64) for c in found
            if len(c) >= min_points]


def pixel_to_lonlat(xy, cfg: dict, lat=None, lon=None):
    """Pixel (column, row) to (lon, lat).

    ``legacy_fixed``: fixed origin and spacing of ``convcoor`` in 2.3, rounded
    to ``decimals``; ``file``: coordinates of the image itself (version 3).
    """
    if cfg["ir"]["grid"] == "legacy_fixed":
        g = cfg["ir"]["legacy_grid"]
        x = np.round(g["dlon"] * xy[:, 0] + g["lon0"], g["decimals"])
        y = np.round(g["dlat"] * xy[:, 1] + g["lat0"], g["decimals"])
    else:
        x = np.asarray(lon, dtype=np.float64)[xy[:, 0].astype(int)]
        y = np.asarray(lat, dtype=np.float64)[xy[:, 1].astype(int)]
    return np.column_stack([x, y])


def search_circle(lon: float, lat: float, r_out_km: float, cfg: dict):
    """Search circle of radius r_out and its extent around the centre.

    ``planar_degrees`` (``circulo`` of 2.3): circle of radius r_out/111.1 degrees,
    the extent is that radius. ``geodesic``: geodesic circle; the extent is
    (west, east, south) in degrees from the centre to the edges of the circle.
    The extent sizes the notch of the ITCZ cut.
    """
    if cfg["search"]["circle"] == "geodesic":
        c = geodesy.circle(lon, lat, r_out_km)
        minx, miny, maxx, _ = c.bounds
        return c, (lon - minx, maxx - lon, lat - miny)
    r_deg = r_out_km / cfg["distance"]["km_per_deg_radii"]
    ang = np.arange(0, np.pi * 2, 0.01)
    circle = Polygon(list(zip(r_deg * np.cos(ang) + lon, r_deg * np.sin(ang) + lat,
                              strict=True)))
    return circle, r_deg


def geodesic_area_km2(geoms) -> np.ndarray:
    """Area on the WGS84 ellipsoid, km² (``areapoly`` of 2.3)."""
    return geodesy.area_km2(geoms)


def empty_clouds() -> gpd.GeoDataFrame:
    """Cloud table with no polygons."""
    return gpd.GeoDataFrame({"area_km2": np.array([], dtype=np.float64)},
                            geometry=[], crs="EPSG:4326")


def cloud_polygons(tb, lon: float, lat: float, r_out_km: float,
                   cfg: dict) -> gpd.GeoDataFrame:
    """Cloud polygons of one fix with their geodesic area (km²).

    ``tb`` is the ``xarray.DataArray`` returned by ``rocloud.mergir.ir_image``.
    """
    if not np.isfinite(r_out_km):
        return empty_clouds()
    seg = cfg["segmentation"]
    mask = cloud_mask(tb.values, seg["tb_threshold_c"],
                      seg["drop_coldest_when_complete"])
    contours = find_contours(mask, seg["min_contour_points"])
    lat_px, lon_px = tb["lat"].values, tb["lon"].values
    geoms = np.array([Polygon(pixel_to_lonlat(c, cfg, lat_px, lon_px))
                      for c in contours], dtype=object)
    circle, extent = search_circle(lon, lat, r_out_km, cfg)
    geoms = geoms[shapely.intersects(geoms, circle)] if len(geoms) else geoms
    if len(geoms) == 0:
        return empty_clouds()
    geoms = itcz.cut(geoms, lon, lat, extent, circle, cfg)
    geoms = shapely.get_parts(geoms) if len(geoms) else geoms
    geoms = geoms[shapely.intersects(geoms, circle)] if len(geoms) else geoms
    if len(geoms) == 0:
        return empty_clouds()
    area = geodesic_area_km2(geoms)
    keep = area >= seg["min_area_km2"]
    return gpd.GeoDataFrame({"area_km2": area[keep]}, geometry=list(geoms[keep]),
                            crs="EPSG:4326")
