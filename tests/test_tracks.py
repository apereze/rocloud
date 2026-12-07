"""Track readers against the inputs and outputs of ROCLOUD 2.3."""

from pathlib import Path

import numpy as np
import pandas as pd

from rocloud.tracks import STANDARD_COLUMNS, parse_coordinate, read_pa21, read_tracks

REG = Path(__file__).parent / "data" / "regression"


def test_parse_coordinate():
    s = pd.Series([" 21.0N", "93.0W", "10.5S", "170.2E"])
    assert parse_coordinate(s).tolist() == [21.0, -93.0, -10.5, 170.2]


def test_alex_matches_legacy_output():
    tr = read_pa21(REG / "alex2010_input.dat", storm_id="AL012010", mws_unit="kmh")
    ref = pd.read_csv(REG / "alex2010_v23.dat", sep="\t", header=None)
    assert list(tr.columns) == STANDARD_COLUMNS
    assert len(tr) == 32
    # same positions and times that ROCLOUD 2.3 wrote
    np.testing.assert_array_equal(tr["lat"], ref[2].astype(float))
    np.testing.assert_array_equal(tr["lon"], ref[3].astype(float))
    stamp = ref[0].astype(str) + ref[1].astype(str).str.zfill(4)
    expected = pd.to_datetime(stamp, format="%Y%m%d%H%M")
    assert (tr["time"].to_numpy() == expected.to_numpy()).all()
    # non-synoptic fixes are kept (0200 and 1500 UTC)
    assert set(tr["time"].dt.hour) >= {2, 15}
    # 46.25 km/h is 25 kt
    assert np.isclose(tr["vmax_ms"].iloc[0], 46.25 / 3.6)
    assert np.isnan(tr["r34_km"].iloc[0])  # -9999 in the input


def test_john_matches_legacy_output():
    tr = read_pa21(REG / "john2024_input.dat", storm_id="EP112024", mws_unit="ms")
    ref = pd.read_csv(REG / "john2024_v23.dat", header=None)
    assert len(tr) == 28
    np.testing.assert_array_equal(tr["lat"], ref[4])
    np.testing.assert_array_equal(tr["lon"], ref[5])
    np.testing.assert_array_equal(tr["r_out_km"], ref[7])
    assert (tr["time"].dt.hour == ref[3]).all()
    assert tr["vmax_ms"].iloc[0] == 10.3
    assert tr["pmin_hpa"].isna().sum() == 4  # 9999 means missing
    assert tr["pmin_hpa"].min() == 962
    assert (tr["lat"] < 15).sum() == 11


def test_basin_file_with_headers_is_detected():
    blocks = read_tracks(REG / "alex2010_pa21_block.dat", mws_unit="kmh")
    single = read_pa21(REG / "alex2010_input.dat", storm_id="AL012010",
                       mws_unit="kmh", storm_name="ALEX")
    assert blocks["storm_id"].unique().tolist() == ["AL012010"]
    assert blocks["storm_name"].iloc[0] == "ALEX"
    pd.testing.assert_frame_equal(blocks, single, check_like=True)
    assert read_tracks(REG / "alex2010_input.dat")["storm_name"].iloc[0] == "UNNAMED"
