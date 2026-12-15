"""Cloud objects of one fix: threshold, contours, polygons and area filter.

``cloud_polygons(tb, lon, lat, r_out_km, cfg)`` turns the IR image of a fix
into the cloud polygons that ROCLOUD measures, in the order of ROCLOUD 2.3
(``process_imagen`` and ``cal_pol``):

1. cloud mask: Tb - 273.15 <= threshold (°C), missing pixels as background;
2. external contours of the mask with OpenCV (at least ``min_contour_points``);
3. contour pixels to longitude/latitude (``ir.grid``) and polygons
   (``segmentation.polygons``, see below);
4. polygons that intersect the search circle of radius ``r_out``;
5. ITCZ cut (``rocloud.itcz``), split of multipolygons, intersection test again.
   With ``itcz.cut_method: pixels`` (v3 candidate) the cut is made on the mask
   instead, before step 2: the pixels whose centre lies in the ITCZ area are set
   clear, so the contours never need a geometric difference or a repair;
6. geodesic area (WGS84) and polygons of at least ``min_area_km2``;
7. (version 3) with ``search.min_inside_fraction`` > 0, a polygon counts only if
   at least that share of its area lies inside the search circle, or at least
   ``search.min_inside_area_km2`` of it (if > 0), or it contains the storm
   centre (``search.keep_center_cloud``). 2.3 counts a cloud as soon as it
   touches the circle; a cloud that is kept still counts whole.

How the polygons are built (``segmentation.polygons``):

- ``opencv_raw`` (2.3): the OpenCV contour, through the centres of the edge
  pixels, as it comes. Where a cloud is joined only through a corner pixel the
  contour runs twice along the same segment and the polygon is invalid. 2.3 (and
  ``itcz.cut``) repairs such polygons with ``buffer(0)`` only when an ITCZ cut
  applies; the result of that repair depends on the GEOS version (zero-area
  spikes kept or dropped).
- ``make_valid`` (v3 candidate): the same contour, repaired at once with
  ``shapely.make_valid(method="structure")``; collapsed spikes are dropped and
  a cloud joined through a corner becomes two polygons touching at a point.
- ``pixel_edges`` (v3 candidate): the outline of the cloud pixels themselves
  (``rasterio.features.shapes``, edge connectivity), holes filled as with the
  external contours of OpenCV. Valid by construction and half a pixel
  (about 2 km) further out than the contour through the pixel centres. Needs
  ``ir.grid: file`` (a regular grid) and ignores ``min_contour_points``.

What one cloud is (``segmentation.connectivity``, ``pixel_edges`` only): with
``8`` (as the OpenCV contours of 2.3) polygons that touch each other at a point,
i.e. parts joined through a corner pixel, form one cloud (a ``MultiPolygon``)
for the area filter and the inside rule, before and after the ITCZ cut; parts
separated by the cut do not touch and stay apart. With ``4`` every polygon is a
cloud of its own. ``make_valid`` works only with ``4``: removing the spikes
deletes the one-pixel links themselves, so the parts no longer touch and the
cloud cannot be rebuilt from the geometry.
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


def valid_parts(geoms) -> np.ndarray:
    """Valid polygons of ``geoms`` (``make_valid``, structure method).

    Zero-area spikes and collapsed contours disappear; a polygon whose parts
    touch only at a point is split into those parts.
    """
    geoms = np.asarray(geoms, dtype=object)
    if len(geoms) == 0:
        return geoms
    fixed = shapely.make_valid(geoms, method="structure", keep_collapsed=False)
    parts = shapely.get_parts(fixed)
    keep = (shapely.get_type_id(parts) == 3) & ~shapely.is_empty(parts)
    return parts[keep]


def _regular_step(x, name: str) -> float:
    """Spacing of a regular 1-D coordinate; ValueError if it is not regular."""
    x = np.asarray(x, dtype=np.float64)
    if x.size < 2:
        raise ValueError(f"{name}: at least two coordinates are needed")
    step = (x[-1] - x[0]) / (x.size - 1)
    if not np.allclose(np.diff(x), step, rtol=1e-3, atol=0.0):
        raise ValueError(f"{name} is not a regular grid; pixel_edges needs one")
    return float(step)


def grid_transform(lon, lat):
    """Affine transform (pixel corners) of the regular grid ``lon`` x ``lat``."""
    from rasterio.transform import Affine

    dx, dy = _regular_step(lon, "lon"), _regular_step(lat, "lat")
    return Affine(dx, 0.0, float(lon[0]) - dx / 2, 0.0, dy, float(lat[0]) - dy / 2)


def pixels_inside(geom, lon, lat) -> np.ndarray:
    """Boolean image: pixels of the grid whose centre lies inside ``geom``."""
    from rasterio import features

    if not geom.is_valid:
        geom = shapely.make_valid(geom)
    return features.geometry_mask([geom], out_shape=(len(lat), len(lon)),
                                  transform=grid_transform(lon, lat),
                                  all_touched=False, invert=True)


def pixel_edge_polygons(mask, lon, lat) -> np.ndarray:
    """Outlines of the groups of cloud pixels connected through their edges.

    Vertices lie on the pixel corners of the regular grid ``lon`` x ``lat``
    (pixel centres). Holes are filled and polygons lying inside another one
    (cloud inside a clear hole of a larger cloud) are dropped, as with the
    external contours of OpenCV.
    """
    from rasterio import features

    transform = grid_transform(lon, lat)
    mask = np.ascontiguousarray(mask, dtype=bool)
    shells = [Polygon(geom["coordinates"][0]) for geom, _ in features.shapes(
        mask.astype(np.uint8), mask=mask, connectivity=4, transform=transform)]
    geoms = np.array(shells, dtype=object)
    if len(geoms) == 0:
        return geoms
    if not shapely.is_valid(geoms).all():   # safety net; not expected
        geoms = valid_parts(geoms)
    inner, outer = shapely.STRtree(geoms).query(geoms, predicate="within")
    drop = np.zeros(len(geoms), dtype=bool)
    drop[inner[inner != outer]] = True
    return geoms[~drop]


def group_touching(geoms) -> np.ndarray:
    """Merge polygons that touch or overlap into one ``MultiPolygon`` each.

    Parts of different clouds never touch (at least one clear pixel lies
    between them), so the groups are the corner-connected clouds.
    """
    geoms = np.asarray(geoms, dtype=object)
    n = len(geoms)
    if n < 2:
        return geoms
    a, b = shapely.STRtree(geoms).query(geoms, predicate="intersects")
    parent = np.arange(n)

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in zip(a[a < b], b[a < b], strict=True):
        ri, rj = root(i), root(j)
        if ri != rj:
            parent[max(ri, rj)] = min(ri, rj)
    labels = np.array([root(i) for i in range(n)])
    out = []
    for label in np.unique(labels):
        members = geoms[labels == label]
        out.append(members[0] if len(members) == 1 else
                   shapely.MultiPolygon(list(shapely.get_parts(members))))
    return np.array(out, dtype=object)


def _clouds_of(geoms, cfg: dict) -> np.ndarray:
    """Group the polygons into clouds as set by ``segmentation.connectivity``."""
    seg = cfg["segmentation"]
    if seg.get("polygons", "opencv_raw") == "opencv_raw":
        return geoms                      # 2.3: one contour, one cloud
    if seg["polygons"] == "pixel_edges" and seg.get("connectivity", 8) == 8:
        return group_touching(shapely.get_parts(geoms))
    return shapely.get_parts(geoms)


def contour_polygons(mask, cfg: dict, lat=None, lon=None) -> np.ndarray:
    """Cloud polygons of the mask in longitude/latitude (``segmentation.polygons``)."""
    seg = cfg["segmentation"]
    method = seg.get("polygons", "opencv_raw")
    if method == "pixel_edges":
        return _clouds_of(pixel_edge_polygons(mask, lon, lat), cfg)
    contours = find_contours(mask, seg["min_contour_points"])
    geoms = np.array([Polygon(pixel_to_lonlat(c, cfg, lat, lon)) for c in contours],
                     dtype=object)
    return _clouds_of(valid_parts(geoms), cfg) if method == "make_valid" else geoms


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
    return gpd.GeoDataFrame({"area_km2": np.array([], dtype=np.float64),
                             "inside_area_km2": np.array([], dtype=np.float64),
                             "inside_fraction": np.array([], dtype=np.float64),
                             "contains_center": np.array([], dtype=bool),
                             "touches_edge": np.array([], dtype=bool)},
                            geometry=[], crs="EPSG:4326")


def touches_edge(geoms, lon, lat) -> np.ndarray:
    """Whether each polygon reaches the outer row or column of the image (its
    contour runs through the centres of the edge pixels): the cloud may go on
    beyond the image and its radius be underestimated."""
    if len(geoms) == 0:
        return np.array([], dtype=bool)
    lon, lat = np.asarray(lon, dtype=np.float64), np.asarray(lat, dtype=np.float64)
    tol = 1e-6
    out = []
    for g in geoms:
        xy = shapely.get_coordinates(g)
        out.append(bool(((xy[:, 0] <= lon.min() + tol) | (xy[:, 0] >= lon.max() - tol)
                         | (xy[:, 1] <= lat.min() + tol)
                         | (xy[:, 1] >= lat.max() - tol)).any()))
    return np.array(out, dtype=bool)


def inside_share(geoms, circle):
    """Geodesic area inside the search circle (km²) and its share of each polygon.

    Computed on repaired copies (contours may touch themselves); the polygons
    themselves are not modified.
    """
    if len(geoms) == 0:
        return np.array([], dtype=np.float64), np.array([], dtype=np.float64)
    valid = shapely.make_valid(np.asarray(geoms, dtype=object))
    total = geodesy.area_km2(valid)
    inside = geodesy.area_km2(shapely.intersection(valid, circle))
    with np.errstate(divide="ignore", invalid="ignore"):
        frac = np.clip(np.where(total > 0, inside / total, 0.0), 0.0, 1.0)
    return inside, frac


def inside_fraction(geoms, circle) -> np.ndarray:
    """Share of the geodesic area of each polygon inside the search circle."""
    return inside_share(geoms, circle)[1]


def contains_center(geoms, lon: float, lat: float) -> np.ndarray:
    """Whether each polygon covers the storm centre."""
    if len(geoms) == 0:
        return np.array([], dtype=bool)
    valid = shapely.make_valid(np.asarray(geoms, dtype=object))
    return shapely.covers(valid, shapely.Point(lon, lat))


def search_rule(area, inside_km2, frac, center, cfg: dict) -> np.ndarray:
    """Which polygons count (area filter of 2.3 plus the v3 inside rule)."""
    keep = area >= cfg["segmentation"]["min_area_km2"]
    search = cfg["search"]
    min_frac = search.get("min_inside_fraction", 0.0)
    if min_frac > 0:
        ok = frac >= min_frac
        min_inside = search.get("min_inside_area_km2", 0.0)
        if min_inside > 0:
            ok |= inside_km2 >= min_inside
        if search.get("keep_center_cloud", False):
            ok |= center
        keep &= ok
    return keep


def cloud_polygons(tb, lon: float, lat: float, r_out_km: float, cfg: dict,
                   return_stages: bool = False):
    """Cloud polygons of one fix with their geodesic area (km²) and the share of
    their area inside the search circle.

    ``tb`` is the ``xarray.DataArray`` returned by ``rocloud.mergir.ir_image``.
    With ``return_stages`` it also returns the intermediate polygons (used by
    the diagnostic scripts, so they follow exactly this procedure).
    """
    stages: dict = {}

    def done(result):
        return (result, stages) if return_stages else result

    if not np.isfinite(r_out_km):
        return done(empty_clouds())
    seg = cfg["segmentation"]
    lat_px, lon_px = tb["lat"].values, tb["lon"].values
    mask = cloud_mask(tb.values, seg["tb_threshold_c"],
                      seg["drop_coldest_when_complete"])
    circle, extent = search_circle(lon, lat, r_out_km, cfg)
    itcz_area = (itcz.itcz_mask(lon, lat, extent, circle, cfg)
                 if cfg["itcz"]["enabled"] else None)
    on_pixels = cfg["itcz"].get("cut_method", "polygon") == "pixels"
    if on_pixels and itcz_area is not None:
        mask &= ~pixels_inside(itcz_area, lon_px, lat_px)
    geoms = contour_polygons(mask, cfg, lat_px, lon_px)
    stages.update(contours=geoms, circle=circle, extent=extent, itcz_mask=itcz_area)
    geoms = geoms[shapely.intersects(geoms, circle)] if len(geoms) else geoms
    stages["touching"] = geoms
    if len(geoms) == 0:
        return done(empty_clouds())
    if not on_pixels:
        geoms = itcz.cut(geoms, lon, lat, extent, circle, cfg)
    if len(geoms):
        geoms = (shapely.get_parts(geoms) if seg["polygons"] == "opencv_raw"
                 else _clouds_of(geoms, cfg))
    geoms = geoms[shapely.intersects(geoms, circle)] if len(geoms) else geoms
    stages["parts"] = geoms
    if len(geoms) == 0:
        return done(empty_clouds())
    area = geodesic_area_km2(geoms)
    inside_km2, frac = inside_share(geoms, circle)
    center = contains_center(geoms, lon, lat)
    keep = search_rule(area, inside_km2, frac, center, cfg)
    stages.update(area=area, inside_area_km2=inside_km2, inside_fraction=frac,
                  contains_center=center, kept=keep)
    edge = (touches_edge(geoms[keep], lon_px, lat_px) if cfg["ir"]["grid"] == "file"
            else np.zeros(int(keep.sum()), dtype=bool))
    table = {"area_km2": area[keep], "inside_area_km2": inside_km2[keep],
             "inside_fraction": frac[keep], "contains_center": center[keep],
             "touches_edge": edge}
    return done(gpd.GeoDataFrame(table, geometry=list(geoms[keep]), crs="EPSG:4326"))
