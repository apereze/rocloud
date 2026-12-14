"""Track readers against the inputs and outputs of ROCLOUD 2.3."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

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


def _ibtracs_like(path):
    """Two storms in the layout of IBTrACS v04 (storm x date_time, char ids)."""
    import xarray as xr

    t0 = np.datetime64("2010-06-25T00:00")
    times = np.array([[t0 + np.timedelta64(3 * k, "h") for k in range(4)]] * 2)
    nan = np.nan
    ds = xr.Dataset(
        {
            "sid": ("storm", np.array([b"2010176N16278", b"2010200N10260"])),
            "name": ("storm", np.array([b"ALEX", b"NOT_NAMED"])),
            "usa_atcf_id": (("storm", "date_time"),
                            np.array([[b"AL012010"] * 4, [b""] * 4])),
            "time": (("storm", "date_time"), times),
            "usa_lat": (("storm", "date_time"),
                        np.array([[16.0, 16.05, 16.1, 16.2], [10.0, 10.1, 10.2, nan]])),
            "usa_lon": (("storm", "date_time"),
                        np.array([[-82.1, -82.2, -82.3, -82.4], [-100.0] * 4])),
            "usa_wind": (("storm", "date_time"),
                         np.array([[25.0, 25.0, 30.0, 30.0], [20.0] * 4])),
            "usa_pres": (("storm", "date_time"),
                         np.array([[1006.0, 1006.0, 1005.0, 1005.0], [1008.0] * 4])),
            # HURDAT2 special record (landfall) at 03 UTC in the first storm
            "usa_record": (("storm", "date_time"),
                           np.array([[b"", b"L", b"", b""], [b""] * 4])),
            "usa_r34": (("storm", "date_time", "quadrant"),
                        np.array([[[0.0] * 4, [0.0] * 4, [60.0, 40.0, 0.0, 20.0],
                                   [0.0] * 4], [[0.0] * 4] * 4])),
        })
    ds.to_netcdf(path)
    return path


def test_ibtracs_synoptic_usa_records(tmp_path):
    tracks = read_tracks(_ibtracs_like(tmp_path / "IBTrACS.NA.test.nc"))
    assert list(tracks.columns) == STANDARD_COLUMNS
    alex = tracks[tracks["storm_id"] == "AL012010"]
    # 00 and 06 UTC and the landfall record at 03 UTC (09 is interpolated)
    assert alex["time"].dt.hour.tolist() == [0, 3, 6]
    assert alex["storm_name"].iloc[0] == "ALEX"
    assert alex["vmax_ms"].tolist() == pytest.approx(
        [25 * 0.514444, 25 * 0.514444, 30 * 0.514444], rel=1e-5)
    assert alex["r34_km"].isna().iloc[0]
    assert alex["r34_km"].iloc[2] == pytest.approx(40.0 * 1.852)   # mean of 60, 40, 20
    assert alex["r_out_km"].isna().all()
    # no ATCF id: the SID; no USA position at 09 UTC is irrelevant (not synoptic)
    other = tracks[tracks["storm_id"] == "2010200N10260"]
    assert other["time"].dt.hour.tolist() == [0, 6]
    assert tracks.attrs["format"] == "ibtracs"


IBTRACS_NA = (Path(__file__).parents[1] / "data" / "raw" / "tracks"
              / "IBTrACS.NA.v04r01.nc")


@pytest.mark.skipif(not IBTRACS_NA.exists(), reason="IBTrACS NA file not present")
def test_ibtracs_alex_matches_the_pa21_track():
    from rocloud.tracks import read_ibtracs

    pa21 = read_pa21(REG / "alex2010_input.dat", storm_id="AL012010", mws_unit="kmh")
    ib = read_ibtracs(IBTRACS_NA, storms=["AL012010"])
    both = pa21.merge(ib, on="time", suffixes=("_pa21", "_ib"))
    assert len(both) == len(pa21)                      # every PA21 fix is in IBTrACS
    assert (both["lat_pa21"] - both["lat_ib"]).abs().max() < 0.051
    assert (both["lon_pa21"] - both["lon_ib"]).abs().max() < 0.051
    # PA21 wrote km/h as kt x 1.85: 0.1 % below kt x 1.852
    np.testing.assert_allclose(both["vmax_ms_pa21"], both["vmax_ms_ib"], rtol=2e-3)
    assert ib["storm_name"].iloc[0] == "ALEX"


def test_selection_box_and_cut_after_35n():
    from rocloud.config import REPO_ROOT, load_config
    from rocloud.tracks import select_storms

    cfg = load_config(REPO_ROOT / "configs" / "default.yaml")
    t = pd.date_range("2010-06-25", periods=6, freq="6h")
    tracks = pd.DataFrame({
        "storm_id": ["A"] * 6 + ["B"] * 6,
        "time": list(t) * 2,
        # A: 4 fixes in the box, then north of 35N and back south
        "lat": [12.0, 15.0, 20.0, 30.0, 36.0, 34.0] + [8.0, 9.0, 12.0, 14.0, 9.0, 9.0],
        # B: only 2 fixes inside the box (the others south of 10N)
        "lon": [-80.0] * 6 + [-100.0] * 6,
    })
    out = select_storms(tracks, cfg)
    assert out["storm_id"].unique().tolist() == ["A"]
    # the track ends before its first fix north of 35N, even if it comes back
    assert out["lat"].tolist() == [12.0, 15.0, 20.0, 30.0]
    legacy = load_config(REPO_ROOT / "configs" / "experiments" / "legacy_v23.yaml")
    assert select_storms(tracks, legacy) is tracks
