"""Segmentation and ITCZ cut: unit tests and polygon regression against 2.3."""

import warnings

import numpy as np
import pandas as pd
import pytest
import shapely
import xarray as xr

from rocloud import geodesy, itcz, mergir, segmentation
from rocloud.config import REPO_ROOT, deep_merge, load_config
from rocloud.tracks import read_pa21

LEGACY = REPO_ROOT / "configs" / "experiments" / "legacy_v23.yaml"
REG = REPO_ROOT / "tests" / "data" / "regression"
REG_CACHE = REPO_ROOT / "data" / "interim" / "ir_regression"
CFG = load_config(LEGACY)


def test_threshold_is_minus_40_celsius_in_float32():
    tb = np.array([[233.0, 234.0, np.nan]], dtype=np.float32)
    mask = segmentation.cloud_mask(tb, -40.0, True)
    assert mask.tolist() == [[True, False, False]]


def test_coldest_pixels_dropped_only_without_missing():
    tb = np.full((5, 5), 200.0, dtype=np.float32)
    tb[2, 2] = 190.0
    assert not segmentation.cloud_mask(tb, -40.0, True)[2, 2]   # issue 9 of 2.3
    assert segmentation.cloud_mask(tb, -40.0, False)[2, 2]      # fixed in v3
    tb[0, 0] = np.nan
    assert segmentation.cloud_mask(tb, -40.0, True)[2, 2]


def test_legacy_grid_matches_convcoor():
    xy = np.array([[0.0, 0.0], [100.0, 200.0], [3299.0, 1100.0]])
    lonlat = segmentation.pixel_to_lonlat(xy, CFG)
    expected_lon = np.round(0.036392212 * xy[:, 0] - 130, 2)
    expected_lat = np.round(0.036388397 * xy[:, 1], 2)
    np.testing.assert_array_equal(lonlat[:, 0], expected_lon)
    np.testing.assert_array_equal(lonlat[:, 1], expected_lat)


def test_disk_gives_one_polygon_of_expected_area():
    yy, xx = np.mgrid[0:200, 0:300]
    tb = np.where((xx - 150) ** 2 + (yy - 100) ** 2 <= 40**2, 200.0, 290.0)
    tb = xr.DataArray(tb.astype(np.float32), dims=("lat", "lon"),
                      coords={"lat": np.arange(200) * 0.0364,
                              "lon": -130 + np.arange(300) * 0.0364})
    tb[0, 0] = np.nan
    out = segmentation.cloud_polygons(tb, -130 + 150 * 0.0364, 100 * 0.0364,
                                      300.0, CFG)
    assert len(out) == 1
    # disk of radius 40 pixels (~162 km): about 8.2e4 km2; the contour runs
    # through the centres of the edge pixels, so slightly less
    assert 7.5e4 < out["area_km2"].iloc[0] < 8.4e4


STEP = 0.0364
# image coordinates, no ITCZ cut: isolates how the polygons are built (V4)
V4_CFG = deep_merge(CFG, {"ir": {"grid": "file"}, "itcz": {"enabled": False},
                          "segmentation": {"min_contour_points": 4}})


def _image(cloud):
    """Tb (200 K cloud, 290 K clear) on a regular grid from 130°W, 0°N."""
    ny, nx = cloud.shape
    tb = xr.DataArray(np.where(cloud, 200.0, 290.0).astype(np.float32),
                      dims=("lat", "lon"),
                      coords={"lat": np.arange(ny) * STEP,
                              "lon": -130 + np.arange(nx) * STEP})
    tb[0, 0] = np.nan   # not a complete image: issue 9 does not apply
    return tb


def _clouds(cloud, method, col, row, connectivity=None):
    if connectivity is None:   # make_valid only works with edge connectivity
        connectivity = 4 if method == "make_valid" else 8
    cfg = deep_merge(V4_CFG, {"segmentation": {"polygons": method,
                                               "connectivity": connectivity}})
    return segmentation.cloud_polygons(_image(cloud), -130 + col * STEP, row * STEP,
                                       300.0, cfg)


def test_pixel_edges_area_is_the_area_of_the_pixels():
    yy, xx = np.mgrid[0:200, 0:300]
    cloud = (xx - 150) ** 2 + (yy - 100) ** 2 <= 40**2
    raw = _clouds(cloud, "opencv_raw", 150, 100)
    fixed = _clouds(cloud, "make_valid", 150, 100)
    edges = _clouds(cloud, "pixel_edges", 150, 100)
    assert len(raw) == len(fixed) == len(edges) == 1
    assert shapely.is_valid(np.array(edges.geometry)).all()
    # a valid contour is not changed by make_valid
    assert fixed["area_km2"].iloc[0] == pytest.approx(raw["area_km2"].iloc[0])
    lon0, lat0 = -130 + 150 * STEP, 100 * STEP
    pixel = geodesy.area_km2(np.array([shapely.box(lon0, lat0, lon0 + STEP,
                                                   lat0 + STEP)]))[0]
    assert edges["area_km2"].iloc[0] == pytest.approx(cloud.sum() * pixel, rel=5e-3)
    # the contour runs through the centres of the edge pixels: half a pixel inside
    assert raw["area_km2"].iloc[0] < edges["area_km2"].iloc[0]


def test_cloud_joined_through_a_corner():
    cloud = np.zeros((150, 150), dtype=bool)
    cloud[50:70, 50:70] = True      # two 20 x 20 squares that share
    cloud[70:90, 70:90] = True      # only the corner of pixels (69,69)-(70,70)
    raw = _clouds(cloud, "opencv_raw", 70, 70)
    # 2.3: one invalid polygon
    assert len(raw) == 1 and not raw.geometry.iloc[0].is_valid
    # make_valid drops the diagonal link: two valid polygons that do not touch
    fixed = _clouds(cloud, "make_valid", 70, 70)
    assert len(fixed) == 2
    assert shapely.is_valid(np.array(fixed.geometry)).all()
    assert not shapely.intersects(*fixed.geometry)
    # pixel_edges: the two squares share a corner point
    one = _clouds(cloud, "pixel_edges", 70, 70, connectivity=8)
    assert len(one) == 1
    assert one.geometry.iloc[0].geom_type == "MultiPolygon"
    two = _clouds(cloud, "pixel_edges", 70, 70, connectivity=4)
    assert len(two) == 2
    for out in (one, two):
        assert shapely.is_valid(np.array(out.geometry)).all()
    # same pixels, grouped differently
    assert one["area_km2"].sum() == pytest.approx(two["area_km2"].sum())


def test_clouds_one_pixel_apart_stay_apart():
    cloud = np.zeros((150, 150), dtype=bool)
    cloud[50:70, 50:70] = True
    cloud[50:70, 71:91] = True      # one clear column between them
    for method in ("opencv_raw", "make_valid", "pixel_edges"):
        assert len(_clouds(cloud, method, 70, 60)) == 2, method


def test_corner_part_counts_with_its_cloud():
    # a big square around the centre and a small one (about 400 km2) joined
    # through a corner, outside the circle: with 8 it is part of the big cloud,
    # with 4 it is a cloud of its own and is dropped
    cloud = np.zeros((300, 300), dtype=bool)
    cloud[100:200, 100:200] = True
    cloud[200:205, 200:205] = True
    cfg = {"search": {"min_inside_fraction": 0.25, "min_inside_area_km2": 0.0,
                      "keep_center_cloud": False}}
    for connectivity, n_parts in ((8, 2), (4, 1)):
        c = deep_merge(V4_CFG, cfg)
        c = deep_merge(c, {"segmentation": {"polygons": "pixel_edges",
                                            "connectivity": connectivity,
                                            "min_area_km2": 800.0}})
        out = segmentation.cloud_polygons(_image(cloud), -130 + 150 * STEP,
                                          150 * STEP, 150.0, c)
        assert len(out) == 1
        assert len(shapely.get_parts(out.geometry.iloc[0])) == n_parts


def test_cloud_inside_a_clear_hole_is_not_counted_twice():
    yy, xx = np.mgrid[0:200, 0:300]
    r2 = (xx - 150) ** 2 + (yy - 100) ** 2
    cloud = ((r2 >= 30**2) & (r2 <= 45**2)) | (r2 <= 10**2)   # ring and island
    for method in ("opencv_raw", "make_valid", "pixel_edges"):
        out = _clouds(cloud, method, 150, 100)
        assert len(out) == 1, method


def test_itcz_cut_on_pixels_matches_the_polygon_cut():
    # storm at 10.9N; a cloud bar from 9.1N to 10.9N west of it crosses the top of
    # the ITCZ band (10N) and enters the notch below the storm. The bar starts at
    # column 5: pixel centres exactly on the edge of the ITCZ area (130W) are not
    # cleared, as in the real crop, whose first column is at 129.998W.
    cloud = np.zeros((400, 300), dtype=bool)
    cloud[250:300, 5:106] = True
    lon, lat = -130 + 150 * STEP, 300 * STEP
    out, stages = {}, {}
    for method in ("polygon", "pixels"):
        cfg = deep_merge(V4_CFG, {"itcz": {"enabled": True, "lat_max_deg": 10.0,
                                           "north_branch": False,
                                           "cut_method": method}})
        out[method], stages[method] = segmentation.cloud_polygons(
            _image(cloud), lon, lat, 300.0, cfg, return_stages=True)
    area = stages["pixels"]["itcz_mask"]
    assert area is not None
    assert len(out["pixels"]) == len(out["polygon"]) == 1
    # no vertex left inside the ITCZ area
    xy = shapely.get_coordinates(np.array(out["pixels"].geometry))
    assert not shapely.contains_xy(area, xy[:, 0], xy[:, 1]).any()
    # the two cuts differ by less than one row of pixels along the cut
    assert out["pixels"]["area_km2"].sum() == pytest.approx(
        out["polygon"]["area_km2"].sum(), rel=0.05)


def test_clouds_at_the_edge_of_the_image_are_flagged():
    yy, xx = np.mgrid[0:200, 0:300]
    inside = (xx - 150) ** 2 + (yy - 100) ** 2 <= 30**2
    at_edge = (xx - 10) ** 2 + (yy - 100) ** 2 <= 30**2       # cut by column 0
    out = _clouds(inside | at_edge, "opencv_raw", 80, 100)
    assert sorted(out["touches_edge"].tolist()) == [False, True]


def test_pixel_edges_needs_a_regular_grid():
    with pytest.raises(ValueError, match="regular"):
        segmentation._regular_step(np.array([0.0, 1.0, 3.0]), "lon")


def test_min_inside_fraction_drops_clouds_that_barely_touch():
    dx = 0.036392212
    yy, xx = np.mgrid[0:400, 0:600]
    cx, cy = 150, 200
    r_out = 300.0
    r_px = r_out / 111.1 / dx                    # radius of the 2.3 circle in pixels
    inner = (xx - cx) ** 2 + (yy - cy) ** 2 <= 20**2
    edge = (xx - (cx + r_px + 25)) ** 2 + (yy - cy) ** 2 <= 30**2  # 5 px inside
    tb = np.where(inner | edge, 200.0, 290.0).astype(np.float32)
    tb[0, 0] = np.nan
    tb = xr.DataArray(tb, dims=("lat", "lon"),
                      coords={"lat": np.arange(400) * 0.036388397,
                              "lon": -130 + np.arange(600) * dx})
    lon, lat = -130 + cx * dx, cy * 0.036388397
    no_itcz = deep_merge(CFG, {"itcz": {"enabled": False}})
    touching = segmentation.cloud_polygons(tb, lon, lat, r_out, no_itcz)
    assert len(touching) == 2                    # 2.3: touching is enough
    frac = np.sort(touching["inside_fraction"].to_numpy())
    assert frac[0] < 0.1 and frac[1] == pytest.approx(1.0)
    strict = deep_merge(no_itcz, {"search": {"min_inside_fraction": 0.25}})
    kept = segmentation.cloud_polygons(tb, lon, lat, r_out, strict)
    assert len(kept) == 1 and kept["inside_fraction"].iloc[0] == pytest.approx(1.0)


def test_large_center_cloud_survives_the_inside_rule():
    dx = 0.036392212
    yy, xx = np.mgrid[0:400, 0:600]
    cx, cy = 150, 200
    big = (xx - cx) ** 2 + (yy - cy) ** 2 <= 120**2  # ~485 km, circle ~300 km
    tb = np.where(big, 200.0, 290.0).astype(np.float32)
    tb[0, 0] = np.nan
    tb = xr.DataArray(tb, dims=("lat", "lon"),
                      coords={"lat": np.arange(400) * 0.036388397,
                              "lon": -130 + np.arange(600) * dx})
    lon, lat = -130 + cx * dx, cy * 0.036388397
    base = deep_merge(CFG, {"itcz": {"enabled": False},
                            "search": {"min_inside_fraction": 0.5}})
    alone = segmentation.cloud_polygons(tb, lon, lat, 300.0, base)
    assert len(alone) == 0                       # only ~38 % of it is inside
    center = deep_merge(base, {"search": {"keep_center_cloud": True}})
    kept = segmentation.cloud_polygons(tb, lon, lat, 300.0, center)
    assert len(kept) == 1 and bool(kept["contains_center"].iloc[0])
    by_area = deep_merge(base, {"search": {"min_inside_area_km2": 5.0e4}})
    kept = segmentation.cloud_polygons(tb, lon, lat, 300.0, by_area)
    assert len(kept) == 1 and kept["inside_area_km2"].iloc[0] > 5.0e4


def test_itcz_castle_has_the_vertices_of_2_3():
    c = itcz.castle(-99.2, 12.2, 5.0, 15.0, CFG)
    np.testing.assert_allclose(np.array(c.exterior.coords)[:-1], [
        (-130, 0), (-130, 15), (-104.2, 15), (-104.2, 7.2), (-94.2, 7.2),
        (-94.2, 15), (-10, 15), (-10, 0)])
    circle, _ = segmentation.search_circle(-99.2, 12.2, 555.5, CFG)
    assert itcz.itcz_mask(-99.2, 12.2, 5.0, circle, CFG) is not None
    far, _ = segmentation.search_circle(-80.0, 30.0, 555.5, CFG)
    mask = itcz.itcz_mask(-80.0, 30.0, 5.0, far, CFG)
    assert mask.bounds[3] == 25.0  # column up to lat - r, band at 15.1N
    assert (-130.0, 15.1) in list(mask.exterior.coords)
    v3 = deep_merge(CFG, {"itcz": {"north_branch": False}})
    assert itcz.itcz_mask(-80.0, 30.0, 5.0, far, v3) is None
    assert itcz.itcz_mask(-99.2, 12.2, 5.0, circle, v3) is not None


def _legacy_polygons(case):
    table = pd.read_csv(REG / f"legacy_polygons_{case}.csv.gz")
    table["geometry"] = shapely.from_wkb(table["wkb_hex"].map(bytes.fromhex))
    return table


# Polygons repaired with buffer(0) may keep or lose zero-area "spikes" (one-pixel
# protrusions traced out and back) depending on the GEOS version: the vertex set
# changes, the area does not. Those are reported, not failed.
SPIKE_SYMDIFF_KM2 = 0.01
SPIKE_REL_AREA = 1e-5
KM2_PER_DEG2 = 111.1**2


def _classify(new_geom, new_area, old_geom, old_area):
    if shapely.equals_exact(shapely.normalize(new_geom), shapely.normalize(old_geom),
                            tolerance=1e-9):
        return "identical"
    symdiff = shapely.area(shapely.symmetric_difference(new_geom, old_geom))
    if (symdiff * KM2_PER_DEG2 <= SPIKE_SYMDIFF_KM2
            and abs(new_area - old_area) <= SPIKE_REL_AREA * old_area):
        return "repair"
    return "different"


@pytest.mark.parametrize("case, input_name, unit", [
    ("alex2010", "alex2010_input.dat", "kmh"),
    ("john2024", "john2024_input.dat", "ms"),
])
def test_polygons_equal_legacy(case, input_name, unit):
    if not (REG / f"legacy_polygons_{case}.csv.gz").exists():
        pytest.skip("run scripts/dump_legacy_polygons.py in rocloud-legacy first")
    if not REG_CACHE.exists():
        pytest.skip("regression IR cache not built")
    cfg = deep_merge(CFG, {"paths": {"ir_cache": str(REG_CACHE)},
                           "ir": {"sources": ["cache"]}})
    ref = _legacy_polygons(case)
    tracks = read_pa21(REG / input_name, mws_unit=unit)
    problems, repairs = [], []
    for i, fix in tracks.iterrows():
        tb = mergir.ir_image(fix["time"], cfg)
        new = segmentation.cloud_polygons(tb, fix["lon"], fix["lat"],
                                          fix["r_out_km"], cfg)
        old = ref[ref["fix"] == i]
        if len(new) != len(old):
            problems.append(f"fix {i}: {len(new)} polygons, 2.3 had {len(old)}")
            continue
        new_geoms, old_geoms = np.array(new.geometry), np.array(old["geometry"])
        for j, g_old in enumerate(old_geoms):
            # pair with the new polygon that overlaps it most
            k = int(np.argmax(shapely.area(shapely.intersection(new_geoms, g_old))))
            label = _classify(new_geoms[k], new["area_km2"].iloc[k],
                              g_old, old["area_km2"].iloc[j])
            if label == "repair":
                repairs.append(f"fix {i} polygon {j}")
            elif label == "different":
                problems.append(f"fix {i} polygon {j}: different geometry")
    if repairs:
        warnings.warn(f"{case}: {len(repairs)} polygons differ only by zero-area "
                      f"repair spikes (GEOS version): {', '.join(repairs)}",
                      stacklevel=1)
    assert not problems, "\n".join(problems)
