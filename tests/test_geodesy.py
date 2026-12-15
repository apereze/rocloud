"""Geodesic distances, circle and arcs (option ``distance.method: geodesic``)."""

import numpy as np
import pytest
from shapely.geometry import box

from rocloud import geodesy, itcz, segmentation
from rocloud.config import REPO_ROOT, deep_merge, load_config
from rocloud.metrics import RADII, solidity
from rocloud.radii import quadrant_radii

LEGACY = load_config(REPO_ROOT / "configs" / "experiments" / "legacy_v23.yaml")
GEO = deep_merge(LEGACY, {"distance": {"method": "geodesic"},
                          "search": {"circle": "geodesic"}})


def test_zonal_degree_shrinks_with_latitude():
    equator = geodesy.distance_km(-90.0, 0.0, -89.0, 0.0)[0]
    at25 = geodesy.distance_km(-90.0, 25.0, -89.0, 25.0)[0]
    assert equator == pytest.approx(111.32, abs=0.01)
    assert at25 == pytest.approx(equator * np.cos(np.radians(25)), rel=0.005)
    # meridional degree barely changes
    assert geodesy.distance_km(-90.0, 25.0, -90.0, 26.0)[0] == pytest.approx(110.8,
                                                                             abs=0.2)


def test_geodesic_radii_versus_2_3():
    cell = box(-91.0, 24.5, -89.0, 25.5)  # 2 deg wide, 1 deg high, centred at 25N
    planar = quadrant_radii([cell], -90.0, 25.0, LEGACY)
    geodesic = quadrant_radii([cell], -90.0, 25.0, GEO)
    assert planar[0] == np.round(np.hypot(1.0, 0.5) * 111.1, 2)
    expected = geodesy.distance_km(-90.0, 25.0, -89.0, 25.5)[0]
    assert geodesic[0] == np.round(expected, 2)
    assert geodesic[0] < planar[0]


def test_geodesic_search_circle_and_notch():
    circle, extent = segmentation.search_circle(-95.0, 25.0, 600.0, GEO)
    xy = np.asarray(circle.exterior.coords)[:-1]
    assert len(xy) == 629
    d = geodesy.distance_km(-95.0, 25.0, xy[:, 0], xy[:, 1])
    np.testing.assert_allclose(d, 600.0, atol=1e-3)
    west, east, south = extent
    assert west == pytest.approx(east, rel=1e-3) and west > south  # wider in lon
    c = itcz.castle(-95.0, 25.0, extent, 15.0, GEO)
    assert np.asarray(c.exterior.coords)[3, 1] == pytest.approx(25.0 - south)
    # a number keeps the square notch of 2.3
    np.testing.assert_allclose(np.asarray(itcz.castle(-95, 25, 2.0, 15, LEGACY)
                                          .exterior.coords)[2:6],
                               [(-97, 15), (-97, 23), (-93, 23), (-93, 15)])


def test_geodesic_arcs_area():
    arc = geodesy.arc_polygon(-95.0, 20.0, [500.0, 500.0, 500.0, 500.0])
    area = geodesy.area_km2([arc])[0]
    assert area == pytest.approx(np.pi * 500.0**2, rel=0.005)


def test_solidity_follows_distance_method():
    import geopandas as gpd
    import pandas as pd

    tracks = pd.DataFrame({"lon": [-95.0], "lat": [25.0]})
    radii = pd.DataFrame([[300.0, 300.0, 300.0, 300.0]], columns=RADII)
    cloud = box(-96.0, 24.0, -94.0, 26.0)
    clouds = gpd.GeoDataFrame({"fix": [0], "area_km2": geodesy.area_km2([cloud])},
                              geometry=[cloud], crs="EPSG:4326")
    s_planar = solidity(tracks, radii, clouds, LEGACY)[0]
    s_geo = solidity(tracks, radii, clouds, GEO)[0]
    # the 2.3 arcs are drawn in degrees: r/111.1 degrees of longitude is only
    # about 0.9 r km at 25N, so they enclose less area and S comes out larger
    assert s_geo < s_planar


def test_azimuth_quadrants_have_no_box_limits():
    from rocloud.radii import quadrant_masks

    cfg = load_config(REPO_ROOT / "configs" / "default.yaml")
    # points NE, NW, SW, SE of a centre at 30N 140W (outside the 2.3 boxes)
    x = np.array([-139.0, -141.0, -141.0, -139.0, -140.0])
    y = np.array([31.0, 31.0, 29.0, 29.0, 31.0])           # last: due north
    m = quadrant_masks(x, y, -140.0, 30.0, cfg)
    assert m["ne"].tolist() == [True, False, False, False, True]
    assert m["nw"].tolist() == [False, True, False, False, False]
    assert m["sw"].tolist() == [False, False, True, False, False]
    assert m["se"].tolist() == [False, False, False, True, False]
