"""Segmentation and ITCZ cut: unit tests and polygon regression against 2.3."""

import warnings

import numpy as np
import pandas as pd
import pytest
import shapely
import xarray as xr

from rocloud import itcz, mergir, segmentation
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
