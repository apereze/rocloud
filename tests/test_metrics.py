"""Quadrant radii and metrics: unit tests and the decisive regression against 2.3."""

import warnings

import numpy as np
import pandas as pd
import pytest
from shapely.geometry import Polygon, box

from rocloud import metrics
from rocloud.config import REPO_ROOT, deep_merge, load_config
from rocloud.pipeline import run_storm
from rocloud.radii import quadrant_radii
from rocloud.tracks import read_pa21

LEGACY = REPO_ROOT / "configs" / "experiments" / "legacy_v23.yaml"
REG = REPO_ROOT / "tests" / "data" / "regression"
REG_CACHE = REPO_ROOT / "data" / "interim" / "ir_regression"
CFG = load_config(LEGACY)
K = 111.1


def test_radii_of_a_square_count_shared_vertices_in_both_quadrants():
    square = box(-91.0, 19.0, -89.0, 21.0)       # centred on (-90, 20)
    r = quadrant_radii([square], -90.0, 20.0, CFG)
    np.testing.assert_allclose(r, np.round(np.sqrt(2) * K, 2))
    east = Polygon([(-90, 19), (-88, 19), (-88, 21), (-90, 21)])
    r = quadrant_radii([east], -90.0, 20.0, CFG)
    # vertices on the centre meridian belong to NW and SW as well
    assert r[0] == r[3] == np.round(np.hypot(2, 1) * K, 2)
    assert r[1] == r[2] == K


def test_empty_quadrant_and_latitude_cutoff():
    ne_only = box(-89.5, 20.5, -88.0, 22.0)
    r = quadrant_radii([ne_only], -90.0, 20.0, CFG)
    assert r[0] > 0 and (r[1:] == 0).all()
    assert np.isnan(quadrant_radii([ne_only], -90.0, 36.0, CFG)).all()
    assert np.isnan(quadrant_radii([], -90.0, 20.0, CFG)).all()


def test_mean_radius_and_asymmetry_quirk():
    radii = pd.DataFrame({"r_ne": [500.0, np.nan], "r_nw": [0.0, np.nan],
                          "r_sw": [300.0, np.nan], "r_se": [400.0, np.nan]})
    assert metrics.mean_radius(radii)[0] == 400.0           # zeros ignored
    a = metrics.asymmetry(radii, CFG)
    assert a[0] == 1.0                                      # issue 4 of 2.3
    assert a[1] == 0.0 and np.signbit(a[1])                 # -0.0, as 2.3 wrote
    v3 = deep_merge(CFG, {"metrics": {"asymmetry_quadrants": "valid"}})
    a3 = metrics.asymmetry(radii, v3)
    assert a3[0] == 0.4 and np.isnan(a3[1])


V5 = deep_merge(CFG, {"metrics": {"missing_quadrant_radius": "r_out",
                                   "asymmetry_quadrants": "valid",
                                   "dispersion_denominator": "r_out",
                                   "solidity_denominator": "convex_hull"}})


def test_missing_quadrants_take_the_wind_radius():
    nan = np.nan
    radii = pd.DataFrame({"r_ne": [500.0, nan, nan, nan],
                          "r_nw": [0.0, nan, nan, nan],
                          "r_sw": [300.0, nan, nan, nan],
                          "r_se": [400.0, nan, nan, nan]})
    tracks = pd.DataFrame({"lat": [20.0, 20.0, 36.0, 20.0],
                           "r_out_km": [600.0, 600.0, 600.0, 600.0]})
    # 0: one empty quadrant; 1: image without clouds; 2: north of the cut;
    # 3: no image (error)
    errors = ["", "", "", "FileNotFoundError: no image"]
    r, n, source = metrics.fill_missing_quadrants(radii, tracks, errors, V5)
    np.testing.assert_array_equal(r.iloc[0], [500.0, 600.0, 300.0, 400.0])
    np.testing.assert_array_equal(r.iloc[1], [600.0] * 4)
    assert r.iloc[2:].isna().all().all()
    assert source == ["CWCC", "WWWW", "----", "----"]
    np.testing.assert_array_equal(n, [3, 0, nan, nan])
    assert metrics.mean_radius(r)[0] == 450.0
    assert metrics.asymmetry(r, V5)[0] == 0.5
    # 2.3: nothing filled
    r23, n23, source23 = metrics.fill_missing_quadrants(radii, tracks, errors, CFG)
    pd.testing.assert_frame_equal(r23, radii)
    assert source23 == ["C0CC", "----", "----", "----"]


def _clouds(geoms, fix=0):
    import geopandas as gpd

    from rocloud import geodesy
    return gpd.GeoDataFrame({"fix": [fix] * len(geoms),
                             "area_km2": geodesy.area_km2(geoms)},
                            geometry=list(geoms), crs="EPSG:4326")


def test_dispersion_over_r_out():
    tracks = pd.DataFrame({"lon": [-90.0], "lat": [0.0], "r_out_km": [222.22]})
    radii = pd.DataFrame({c: [100.0] for c in metrics.RADII})
    clouds = _clouds([box(-89.5, -0.5, -88.5, 0.5)])    # centroid 1 degree east
    d = metrics.dispersion(tracks, radii, clouds, V5)   # planar: 111.11 km/degree
    assert d[0] == 0.5


def test_solidity_over_the_convex_hull():
    tracks = pd.DataFrame({"lon": [-88.5], "lat": [0.5], "r_out_km": [500.0]})
    radii = pd.DataFrame({c: [100.0] for c in metrics.RADII})
    one = _clouds([box(-89.0, 0.0, -88.0, 1.0)])
    assert metrics.solidity(tracks, radii, one, V5)[0] == 1.0
    # two 1-degree squares 1 degree apart: hull 3 x 1 degrees, S = 2/3
    two = _clouds([box(-90.0, 0.0, -89.0, 1.0), box(-88.0, 0.0, -87.0, 1.0)])
    assert metrics.solidity(tracks, radii, two, V5)[0] == pytest.approx(2 / 3,
                                                                        abs=0.01)


CASES = {
    "alex2010": ("alex2010_input.dat", "kmh", "alex2010_v23.dat", "\t",
                 ["date", "time", "lat", "lon", "MWS", "CPSL"]),
    "john2024": ("john2024_input.dat", "ms", "john2024_v23.dat", ",",
                 ["dd", "mm", "yy", "hh", "lat", "lon", "R34", "R"]),
}
OUT = ["rne", "rnw", "rsw", "rse", "Rp", "A", "D", "S"]
NEW = ["r_ne", "r_nw", "r_sw", "r_se", "r_mean", "asymmetry", "dispersion",
       "solidity"]


@pytest.mark.skipif(not REG_CACHE.exists(), reason="regression IR cache not built")
@pytest.mark.parametrize("case", list(CASES))
def test_storm_equals_rocloud_2_3(case):
    """Decisive test of 2.3.1: every number of the published database."""
    name, unit, ref_name, sep, head = CASES[case]
    cfg = deep_merge(CFG, {"paths": {"ir_cache": str(REG_CACHE)},
                           "ir": {"sources": ["cache"]}})
    result, _ = run_storm(read_pa21(REG / name, mws_unit=unit), cfg)
    ref = pd.read_csv(REG / ref_name, sep=sep, header=None, names=head + OUT)
    problems, inexact = [], []
    for old_col, new_col in zip(OUT, NEW, strict=True):
        old = ref[old_col].astype(float).replace(-9999.0, np.nan).to_numpy()
        new = result[new_col].to_numpy(dtype=float)
        if not np.array_equal(np.isnan(old), np.isnan(new)):
            problems.append(f"{old_col}: missing pattern differs")
            continue
        valid = ~np.isnan(old)
        diff = np.where(valid, np.abs(new - old), 0.0)
        bad = np.flatnonzero(diff > 0.01 + 1e-9)
        if bad.size:
            problems.append(f"{old_col}: |diff| > 0.01 in fixes {bad.tolist()} "
                            f"(max {diff.max():.3f})")
        # values are written with 2 decimals: anything above 1e-9 is a real change
        off = np.flatnonzero(diff > 1e-9)
        if off.size:
            inexact.append(f"{old_col} fixes {off.tolist()}")
    if inexact:
        warnings.warn(f"{case}: equal within 0.01 but not identical: "
                      + "; ".join(inexact), stacklevel=1)
    assert not problems, "\n".join(problems)
