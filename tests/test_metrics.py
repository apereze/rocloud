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
