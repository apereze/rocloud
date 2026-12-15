"""RPB (V8): IMERG half hours, rain masks and radii of the precipitation band."""

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from rocloud import imerg, rpb
from rocloud.config import deep_merge, load_config

CFG = load_config()


def test_half_hours_of_each_time_window():
    t = pd.Timestamp("2010-06-24 18:00")
    assert imerg.half_hours(t, "half_hour_after") == [t]
    assert imerg.half_hours(t, "hour_centered") == [pd.Timestamp("2010-06-24 17:30"), t]
    three = imerg.half_hours(t, "three_hour_centered")
    assert three[0] == pd.Timestamp("2010-06-24 16:30") and len(three) == 6


def test_granule_url_follows_the_imerg_names():
    url = imerg.granule_url(pd.Timestamp("2010-06-24 18:00"), CFG)
    assert url.endswith("3IMERG.20100624-S180000-E182959.1080.V07B.HDF5")
    assert url.startswith("dap4://opendap.earthdata.nasa.gov/collections/C2723754847")


def test_imerg_coverage_starts_in_june_2000():
    assert not imerg.available(pd.Timestamp("2000-05-31 18:00"), CFG)
    assert not imerg.available(pd.Timestamp("2000-06-01 00:00"), CFG)   # 23:30 needed
    assert imerg.available(pd.Timestamp("2000-06-01 00:30"), CFG)


def _granule(rate_patch):
    """One half hour on a 0.1 degree grid, stored time x lon x lat as IMERG."""
    lat, lon = np.arange(10.05, 30.0, 0.1), np.arange(-99.95, -80.0, 0.1)
    rate = np.zeros((1, lon.size, lat.size), dtype="float32")
    rate[0, 95:105, 95:105] = rate_patch          # around (-90, 20)
    rate[0, 0, 0] = -9999.9                       # missing pixel
    return xr.Dataset({"precipitation": (("time", "lon", "lat"), rate)},
                      coords={"time": [0], "lon": lon, "lat": lat})


def test_rain_mask_averages_the_half_hours_and_is_cached(tmp_path, monkeypatch):
    calls = []

    def fake_remote(url, group):
        calls.append(url)
        # 17:30 granule 2 mm/h, 18:00 granule 4 mm/h: mean 3 >= 2.5
        return _granule(2.0 if "S173000" in url else 4.0)

    monkeypatch.setattr(imerg, "_open_remote", fake_remote)
    cfg = deep_merge(CFG, {"paths": {"rain_cache": str(tmp_path)},
                           "ir": {"window": {"margin_deg": 2.0}},
                           "rpb": {"access": "opendap"}})
    rain, missing, lat, lon = imerg.rain_mask(pd.Timestamp("2010-06-24 18:00"),
                                              -90.0, 20.0, 300.0, cfg)
    assert len(calls) == 2
    assert rain.shape == (lat.size, lon.size)
    assert rain.sum() == 100                       # the 10 x 10 patch
    assert (np.abs(lat[rain.any(axis=1)] - 20.0) < 0.6).all()   # lat x lon order
    imerg.rain_mask(pd.Timestamp("2010-06-24 18:00"), -90.0, 20.0, 300.0, cfg)
    assert len(calls) == 2                         # second time from the cache

    one = deep_merge(cfg, {"rpb": {"time_window": "half_hour_after"},
                           "paths": {"rain_cache": str(tmp_path / "b")}})
    calls.clear()
    monkeypatch.setattr(imerg, "_open_remote", lambda url, group: _granule(2.0))
    t = pd.Timestamp("2010-06-24 18:00")
    rain, *_ = imerg.rain_mask(t, -90.0, 20.0, 300.0, one)
    assert rain.sum() == 0                         # 2 mm/h < 2.5


def test_rpb_keeps_rain_that_touches_the_rocloud_area():
    lat, lon = np.arange(10.0, 30.05, 0.1), np.arange(-100.0, -69.95, 0.1)
    yy, xx = np.meshgrid(lat, lon, indexing="ij")
    near = (xx + 86.0) ** 2 + (yy - 20.0) ** 2 <= 1.0       # 1 degree east of 4
    far = (xx + 75.0) ** 2 + (yy - 20.0) ** 2 <= 1.0        # 15 degrees east
    radii = np.array([500.0, 500.0, 500.0, 500.0])
    out = rpb.rpb_radii(near | far, lat, lon, -90.0, 20.0, radii, 500.0, CFG)
    ne, nw, sw, se, mean = out
    assert 450.0 < ne < 560.0 and 450.0 < se < 560.0       # edge of the near patch
    assert nw == 0.0 and sw == 0.0
    assert mean == pytest.approx(np.mean([ne, se]), abs=0.01)
    none = rpb.rpb_radii(far, lat, lon, -90.0, 20.0, radii, 500.0, CFG)
    assert np.isnan(none).all()                     # only rain outside the area


def test_rain_with_one_dap4_request_per_half_hour(tmp_path, monkeypatch):
    from rocloud import dap

    requests = []

    def fake_fetch(url, constraint, timeout=120.0):
        requests.append((url, constraint))
        return _granule(4.0).to_netcdf()                    # time x lon x lat

    monkeypatch.setattr(dap, "fetch_subset", fake_fetch)
    cfg = deep_merge(CFG, {"paths": {"rain_cache": str(tmp_path)},
                           "ir": {"window": {"margin_deg": 2.0}}})
    rain, _, lat, lon = imerg.rain_mask(pd.Timestamp("2010-06-24 18:00"),
                                        -90.0, 20.0, 300.0, cfg)
    assert len(requests) == 2                               # 17:30 and 18:00
    assert requests[0][1].startswith("/Grid/precipitation[0][")
    assert rain.sum() == 100 and rain.shape == (lat.size, lon.size)


def test_inside_rule_drops_rain_that_barely_touches():
    lat, lon = np.arange(10.0, 30.05, 0.1), np.arange(-100.0, -69.95, 0.1)
    yy, xx = np.meshgrid(lat, lon, indexing="ij")
    # long elliptical band from 4.4 to 14 degrees east of the centre: touches the
    # 500 km ROCLOUD area (4.8 degrees) with a tiny part of its area
    band = ((xx + 80.8) / 4.8) ** 2 + ((yy - 20.0) / 0.6) ** 2 <= 1.0
    radii = np.array([500.0, 500.0, 500.0, 500.0])
    whole = rpb.rpb_radii(band, lat, lon, -90.0, 20.0, radii, 500.0, CFG)
    assert whole[0] > 1300.0                                    # 2.3: counts whole
    rule = deep_merge(CFG, {"rpb": {"min_inside_fraction": 0.25}})
    assert np.isnan(rpb.rpb_radii(band, lat, lon, -90.0, 20.0, radii, 500.0,
                                  rule)).all()


def test_imerg_coverage_ends_with_v07_final():
    """IMERG V07 Final ends on 2025-09-30: later fixes have no RPB (no error)."""
    assert imerg.available(pd.Timestamp("2025-09-30 18:00"), CFG)
    assert not imerg.available(pd.Timestamp("2025-10-01 00:00"), CFG)
    assert not imerg.available(pd.Timestamp("2000-06-01 00:00"), CFG)   # needs 31 May 23:30
    assert imerg.available(pd.Timestamp("2000-06-01 06:00"), CFG)
