"""IR images: image choice, OPeNDAP crop with cache, and the regression cache."""

from pathlib import Path

import netCDF4
import numpy as np
import pandas as pd
import pytest
import xarray as xr

from rocloud import mergir
from rocloud.config import REPO_ROOT, deep_merge, load_config

LEGACY = REPO_ROOT / "configs" / "experiments" / "legacy_v23.yaml"
REG_CACHE = REPO_ROOT / "data" / "interim" / "ir_regression"


def test_image_time_rules():
    t = pd.Timestamp("2010-06-30 15:44")
    assert mergir.image_time(t, "floor_hour") == pd.Timestamp("2010-06-30 15:00")
    assert mergir.image_time(t, "nearest_half_hour") == pd.Timestamp("2010-06-30 15:30")
    late = pd.Timestamp("2010-06-30 15:46")
    assert mergir.image_time(late, "nearest_half_hour") == pd.Timestamp(
        "2010-06-30 16:00")
    assert mergir.granule_stamp(pd.Timestamp("2010-06-30 15:30")) == "2010063015"


def _synthetic_granule():
    """Full 'native' grid of 8 x 10 pixels, two half hours, two missing pixels."""
    times = pd.to_datetime(["2010-06-24 18:00", "2010-06-24 18:30"])
    tb = np.arange(2 * 8 * 10, dtype="float32").reshape(2, 8, 10) + 190
    tb[0, 3, 4] = np.nan
    tb[1, 5, 6] = np.nan
    return xr.Dataset(
        {"Tb": (("time", "lat", "lon"), tb, {"units": "K"})},
        coords={"time": times,
                "lat": np.linspace(-1, 1, 8, dtype="float32"),
                "lon": np.linspace(-2, 2, 10, dtype="float32")},
    )


def test_opendap_crop_is_cached_with_legacy_encoding(tmp_path, monkeypatch):
    calls = []

    def fake_remote(url):
        calls.append(url)
        return _synthetic_granule()

    monkeypatch.setattr(mergir, "_open_remote", fake_remote)
    cfg = deep_merge(load_config(LEGACY), {
        "paths": {"ir_cache": str(tmp_path)},
        "ir": {"crop": {"lat_index": [2, 6], "lon_index": [3, 8]}},
    })
    tb = mergir.ir_image(pd.Timestamp("2010-06-24 18:00"), cfg)
    assert tb.shape == (5, 6)
    assert int(tb.isnull().sum()) == 1          # pixel (3, 4) is inside the crop
    assert tb.dtype == np.float32
    assert len(calls) == 1 and "2010062418" in calls[0]

    # the cache file keeps the encoding of the 2.3 files
    path = tmp_path / "merg_2010062418_4km-pixel.nc4"
    with netCDF4.Dataset(path) as nc:
        assert nc["Tb"].dtype == np.float32
        assert nc["Tb"].getncattr("_FillValue") == -9999.0
        assert nc["Tb"].shape == (2, 5, 6)

    # second call is served from the cache, without OPeNDAP
    again = mergir.ir_image(pd.Timestamp("2010-06-24 18:00"), cfg)
    assert len(calls) == 1
    assert again.attrs["rocloud_source"].startswith("cache:")
    np.testing.assert_array_equal(again.values, tb.values)


def test_missing_granule_raises(tmp_path):
    cfg = deep_merge(load_config(LEGACY), {
        "paths": {"ir_cache": str(tmp_path)}, "ir": {"sources": ["cache"]}})
    with pytest.raises(FileNotFoundError):
        mergir.ir_image(pd.Timestamp("2010-06-24 18:00"), cfg)


@pytest.mark.skipif(not (REG_CACHE / "merg_2010062418_4km-pixel.nc4.nc4").exists(),
                    reason="regression IR cache not built "
                           "(scripts/build_regression_ir.py)")
def test_regression_image_equals_legacy_reader():
    cfg = deep_merge(load_config(LEGACY), {
        "paths": {"ir_cache": str(REG_CACHE)}, "ir": {"sources": ["cache"]}})
    tb = mergir.ir_image(pd.Timestamp("2010-06-24 18:00"), cfg)
    assert tb.shape == (1101, 3300)
    assert int(tb.isnull().sum()) == 15439      # measured by compare_ir_crop.py
    assert float(tb.min()) == 190.0 and float(tb.max()) == 329.0
    assert float(tb.lat[0]) == pytest.approx(-0.018191738)
    assert float(tb.lon[0]) == pytest.approx(-129.99798584)
    # same values the 2.3 reader got (masked array with -9999 underneath)
    path = Path(tb.attrs["rocloud_source"].split(":", 1)[1])
    with netCDF4.Dataset(path) as nc:
        legacy = np.ma.filled(nc["Tb"][0, :, :].astype("float32"), np.nan)
    np.testing.assert_array_equal(tb.values, legacy)


def _wide_granule():
    """'Native' grid 2 x 41 x 81 (0.5 degree), cloud (200 K) in a square."""
    times = pd.to_datetime(["2010-06-24 18:00", "2010-06-24 18:30"])
    lat, lon = np.arange(-10, 10.5, 0.5), np.arange(-20, 20.5, 0.5)
    tb = np.full((2, lat.size, lon.size), 290.0, dtype="float32")
    tb[:, 18:23, 38:43] = 200.0
    tb[:, 0, 0] = np.nan
    return xr.Dataset({"Tb": (("time", "lat", "lon"), tb, {"units": "K"})},
                      coords={"time": times, "lat": lat, "lon": lon})


def test_window_from_opendap_then_from_the_stored_mask(tmp_path, monkeypatch):
    from rocloud.segmentation import cloud_mask

    calls = []

    def fake_remote(url):
        calls.append(url)
        return _wide_granule()

    monkeypatch.setattr(mergir, "_open_remote", fake_remote)
    cfg = deep_merge(load_config(), {
        "paths": {"ir_cache": str(tmp_path / "ir"), "mask_cache": str(tmp_path / "m")},
        "ir": {"window": {"margin_deg": 2.0}, "access": "opendap"}})
    # fix at (0, 0), r_out 111 km: half size 3 degrees of latitude
    bounds = mergir.window_bounds(0.0, 0.0, 111.0, cfg)
    assert bounds[:2] == (-3.0, 3.0) and bounds[2] <= -3.0 and bounds[3] >= 3.0
    tb = mergir.ir_image(pd.Timestamp("2010-06-24 18:10"), cfg, 0.0, 0.0, 111.0)
    assert float(tb.lat.min()) >= -3.0 and float(tb.lat.max()) <= 3.0
    assert len(calls) == 1
    files = list((tmp_path / "m").glob("mask_201006241800_*.npz"))
    assert len(files) == 1 and files[0].stat().st_size < 5000

    again = mergir.ir_image(pd.Timestamp("2010-06-24 18:10"), cfg, 0.0, 0.0, 111.0)
    assert len(calls) == 1                         # read from the mask
    assert again.attrs["rocloud_source"].startswith("mask:")
    np.testing.assert_array_equal(cloud_mask(again.values, -40.0, False),
                                  cloud_mask(tb.values, -40.0, False))
    np.testing.assert_array_equal(again.lat, tb.lat)

    # a mask made with another threshold is not used
    other = deep_merge(cfg, {"segmentation": {"tb_threshold_c": -50.0},
                             "ir": {"sources": ["cache"]}})
    with pytest.raises(FileNotFoundError):
        mergir.ir_image(pd.Timestamp("2010-06-24 18:10"), other, 0.0, 0.0, 111.0)


def test_window_needs_the_fix_position():
    with pytest.raises(ValueError, match="lon, lat and r_out"):
        mergir.ir_image(pd.Timestamp("2010-06-24 18:00"), load_config())


def test_window_with_one_dap4_request(tmp_path, monkeypatch):
    from rocloud import dap

    requests = []

    def fake_fetch(url, constraint, timeout=120.0):
        requests.append(constraint)
        return _wide_granule().isel(time=[0]).to_netcdf()   # netCDF bytes

    monkeypatch.setattr(dap, "fetch_subset", fake_fetch)
    cfg = deep_merge(load_config(), {
        "paths": {"ir_cache": str(tmp_path / "ir"), "mask_cache": str(tmp_path / "m")},
        "ir": {"window": {"margin_deg": 2.0}}})
    tb = mergir.ir_image(pd.Timestamp("2010-06-24 18:10"), cfg, 0.0, 0.0, 111.0)
    assert len(requests) == 1 and requests[0].startswith("/Tb[0][")
    assert float(tb.lat.min()) >= -3.0 and float(tb.lat.max()) <= 3.0
    assert int((tb.values < 233).sum()) == 25          # the 5 x 5 cloud square
