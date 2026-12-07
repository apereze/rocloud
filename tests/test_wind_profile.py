"""Outer radius from the W06 profile (V6): same R_W06 as ITCHI and PA21."""

import numpy as np
import pytest

from rocloud.config import REPO_ROOT, deep_merge, load_config
from rocloud.tracks import read_pa21
from rocloud.wind_profile import KNOT_TO_MS, apply_outer_radius, outer_radius_km

LEGACY = load_config(REPO_ROOT / "configs" / "experiments" / "legacy_v23.yaml")
W06 = deep_merge(LEGACY, {"outer_radius": {"source": "w06"}})
REG = REPO_ROOT / "tests" / "data" / "regression"


def test_reproduces_pa21_cases():
    # PA21: Irma 2017-09-09 06 UTC -> 745 km; Willa 2018-10-24 00 UTC -> 812 km
    # (test_reproduces_pa21_cases of itchi-core; approximate inputs, 5 %)
    r = outer_radius_km(np.array([135.0 * KNOT_TO_MS, 50.0]), np.array([22.1, 22.0]))
    np.testing.assert_allclose(r, [745.0, 812.0], rtol=0.05)


def test_undefined_below_the_threshold():
    assert np.isnan(outer_radius_km(np.array([1.5]), np.array([15.0]))[0])


@pytest.mark.parametrize("name, unit", [("alex2010_input.dat", "kmh"),
                                        ("john2024_input.dat", "ms")])
def test_matches_the_outer_radius_of_the_track_files(name, unit):
    # 2000-2020 (PA21 file) and 2021-2024 (2025 extension): R_W06 within 3.5 km
    tracks = read_pa21(REG / name, mws_unit=unit)
    out = apply_outer_radius(tracks, W06)
    np.testing.assert_array_equal(out["r_out_track_km"], tracks["r_out_km"])
    diff = out["r_out_km"] - tracks["r_out_km"]
    assert diff.abs().max() < 3.5


def test_legacy_keeps_the_value_of_the_file():
    tracks = read_pa21(REG / "alex2010_input.dat", mws_unit="kmh")
    assert apply_outer_radius(tracks, LEGACY) is tracks
