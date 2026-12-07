# Measured effect of each change (base: `legacy_v23`)

Tables produced by `scripts/compare_configs.py`; jumps explained with
`scripts/explain_fix_change.py`. Differences are new − base.

## V1. Image coordinates and image time (2026-12-07)

Sample: the 60 regression fixes (Alex 2010, John 2024).

### `ir.grid: file` (coordinates of the image instead of the fixed grid of 2.3)

| variable | fixes | mean_diff | mean_abs_diff | max_abs_diff | pct_changed | missing_changed |
|---|---|---|---|---|---|---|
| r_ne | 60 | -2.812 | 2.821 | 28.890 | 100.000 | 0 |
| r_nw | 60 | -0.725 | 1.251 | 6.790 | 100.000 | 0 |
| r_sw | 60 | 4.821 | 4.941 | 206.010 | 96.667 | 0 |
| r_se | 60 | -0.054 | 1.001 | 3.300 | 100.000 | 0 |
| r_mean | 60 | 0.308 | 1.467 | 50.260 | 100.000 | 0 |
| asymmetry | 60 | -0.001 | 0.006 | 0.150 | 26.667 | 0 |
| dispersion | 60 | 0.002 | 0.004 | 0.110 | 18.333 | 0 |
| solidity | 60 | 0.000 | 0.001 | 0.010 | 5.000 | 0 |

The fixed grid of `convcoor` placed the clouds about 0.018° (≈ 2 km) north of
their position and drifted in longitude towards the east. With the coordinates
of the image, 95 % of the quadrant radii move by less than 3.2 km (median
0.8-2.4 km); r_ne shrinks by 2.8 km on average.

Three fixes jump (Alex 2010 fix 1: r_sw +206 km; John 2024 fix 19: r_ne −29 km;
fix 17: r_ne −9 km). No cloud enters or leaves in any of them: a large cloud lies
across the parallel of the centre, and the 2-km shift moves its farthest
vertices from one quadrant box to the next (Alex: the western edge of the cloud
that sets the NW radius falls south of 16.0°N and becomes the SW radius,
795 km instead of 589 km). This sensitivity of the quadrant radii to vertices
on the quadrant boundaries is a property of the method, present in 2.3 and
independent of this change; it affects 3 of 60 fixes here. Quadrant-free size
measures (r_eq, V5) are not affected by it.

### `ir.time_rule: nearest_half_hour`

No change in any variable (all fixes are on the hour, so the nearest half-hour
image is the HH:00 image used by 2.3). Serves as a control of the tool.

**Decision:** both options are adopted for version 3 (they are the values of
`configs/default.yaml`).

## V2. Geodesic distances and search circle (2026-12-07)

Sample: the 60 regression fixes. Cumulative run (`--cumulative`): each table is
the effect of one change on top of the previous ones.

### `distance.method: geodesic` (on top of V1)

| variable | fixes | mean_diff | mean_abs_diff | max_abs_diff | pct_changed | missing_changed |
|---|---|---|---|---|---|---|
| r_ne | 60 | -35.869 | 35.869 | 119.040 | 100.000 | 0 |
| r_nw | 60 | -23.009 | 23.009 | 69.670 | 100.000 | 0 |
| r_sw | 60 | -19.376 | 19.376 | 68.580 | 100.000 | 0 |
| r_se | 60 | -16.315 | 16.315 | 50.020 | 100.000 | 0 |
| r_mean | 60 | -23.642 | 23.642 | 65.970 | 100.000 | 0 |
| asymmetry | 60 | -0.002 | 0.015 | 0.070 | 73.333 | 0 |
| dispersion | 60 | 0.002 | 0.003 | 0.010 | 35.000 | 0 |
| solidity | 60 | 0.002 | 0.005 | 0.020 | 48.333 | 0 |

Pure change of metric: every radius shrinks, without jumps, because
sqrt(dlon² + dlat²) × 111.1 km overstates zonal distances by 1/cos(latitude).
Rp falls by 29 km on average in Alex 2010 (16-24°N) and 18 km in John 2024
(12-18°N); NE radii, usually elongated towards the east, fall most. A, D and S
barely move (they are ratios).

### `search.circle: geodesic` (on top of the previous)

| variable | fixes | mean_diff | mean_abs_diff | max_abs_diff | pct_changed | missing_changed |
|---|---|---|---|---|---|---|
| r_ne | 60 | 14.200 | 14.200 | 493.620 | 11.667 | 0 |
| r_nw | 60 | 10.193 | 10.193 | 268.810 | 11.667 | 0 |
| r_sw | 60 | 28.788 | 28.788 | 440.430 | 41.667 | 0 |
| r_se | 60 | 24.640 | 24.640 | 525.880 | 33.333 | 0 |
| r_mean | 60 | 19.455 | 19.455 | 131.470 | 66.667 | 0 |
| asymmetry | 60 | -0.009 | 0.028 | 0.230 | 36.667 | 0 |
| dispersion | 60 | 0.000 | 0.005 | 0.120 | 28.333 | 0 |
| solidity | 60 | -0.010 | 0.011 | 0.100 | 35.000 | 0 |

The circle of 2.3 had a radius of r_out/111.1 degrees in both directions; at
12-24°N a degree of longitude is 101-109 km, so it was an ellipse 2-9 % narrower
east-west than a circle of r_out km. The geodesic circle admits more clouds, and
radii only grow (40 fixes up, none down; 29 of 60 with a jump above 5 km). Two
thresholds of the method are responsible, identified with
`scripts/explain_fix_change.py`:

- **edge of the search circle**: a cloud only has to touch the circle to count
  whole. John 2024 fix 22: a cloud of 1588 km² 0.084° (≈ 9 km) outside the 2.3
  ellipse now touches the circle; its farthest vertex sets r_ne = 827 km
  (333 km before, r_out = 795 km). Alex 2010 fix 24: a cloud of 19 645 km²
  0.058° outside the ellipse sets r_sw = 1103 km (807 km before).
- **ITCZ notch**: the notch takes the extent of the circle, slightly wider, and
  ITCZ clouds near its edge survive. John 2024 fix 2 (12.5°N): a cloud of
  13 744 km² at 7.7°N, 95.7°W, removed by the ITCZ cut before, now sets
  r_se = 769 km (243 km before).

### All changes of V1 and V2 against `legacy_v23`

| variable | fixes | mean_diff | mean_abs_diff | max_abs_diff | pct_changed | missing_changed |
|---|---|---|---|---|---|---|
| r_ne | 60 | -24.481 | 47.302 | 478.120 | 100.000 | 0 |
| r_nw | 60 | -13.541 | 29.976 | 217.110 | 100.000 | 0 |
| r_sw | 60 | 14.233 | 39.924 | 436.700 | 100.000 | 0 |
| r_se | 60 | 8.271 | 37.760 | 523.580 | 100.000 | 0 |
| r_mean | 60 | -3.879 | 29.820 | 123.910 | 100.000 | 0 |
| asymmetry | 60 | -0.013 | 0.041 | 0.220 | 80.000 | 0 |
| dispersion | 60 | 0.004 | 0.006 | 0.020 | 53.333 | 0 |
| solidity | 60 | -0.008 | 0.014 | 0.100 | 50.000 | 0 |

The shorter metric and the wider circle nearly cancel on average (Rp −3.9 km)
but not fix by fix (mean |ΔRp| = 30 km, up to 124 km).

**Decision:** both options are adopted for version 3. Geodesic distances are
the correct measure, and the geodesic circle is what the method states (a
search radius of r_out km); the ellipse of 2.3 was an artefact of working in
degrees. The sensitivity of the radii to the edge of the circle and of the ITCZ
notch is a property of the method, to be reported as part of its uncertainty.

## V3. ITCZ band 0-10°N (2026-12-07)

Sample: the 60 regression fixes. Base: `legacy_v23` with V1 and V2 adopted.

### `itcz.lat_max_deg: 10.0`

| variable | fixes | mean_diff | mean_abs_diff | max_abs_diff | pct_changed | missing_changed |
|---|---|---|---|---|---|---|
| r_ne | 60 | 10.728 | 10.728 | 477.900 | 6.667 | 0 |
| r_nw | 60 | 11.735 | 11.735 | 271.480 | 10.000 | 0 |
| r_sw | 60 | 51.136 | 51.136 | 431.410 | 35.000 | 0 |
| r_se | 60 | 9.270 | 9.270 | 174.580 | 10.000 | 0 |
| r_mean | 60 | 20.718 | 20.718 | 181.220 | 40.000 | 0 |
| asymmetry | 60 | 0.020 | 0.025 | 0.280 | 33.333 | 0 |
| dispersion | 60 | 0.005 | 0.007 | 0.090 | 26.667 | 0 |
| solidity | 60 | -0.006 | 0.007 | 0.070 | 28.333 | 0 |

Clouds between 10 and 15°N are no longer taken as ITCZ convection, so radii only
grow, mostly to the south. The effect depends on latitude: John 2024 (11 fixes
south of 15°N) gains 39 km of Rp on average (r_sw +87 km; 15 of 28 fixes
change), Alex 2010 (16-24°N) 5 km (9 of 32 fixes, those whose circle reaches the
band).

**Decision:** adopted (the band of the 2024 article; decided on 2026-12-07).

## V3b. Minimum share of a cloud inside the search circle (preliminary)

Base: `legacy_v23` with V1, V2 and V3 adopted. Each value against that base.

| `min_inside_fraction` | Rp mean diff (km) | fixes with Rp changed | radii dropping > 200 km |
|---|---|---|---|
| 0.10 | −31.9 | 17 / 60 | 20 |
| 0.25 | −54.0 | 28 / 60 | 30 |
| 0.50 | −84.0 | 39 / 60 | 44 |

Full tables in `outputs/diagnostics/impact_20261207_145119.md`.

**Problem found:** a share of area alone removes the main cloud mass of the
storm when it is much larger than the search circle. With 0.5, Alex 2010 fix 1
loses 515 km of Rp and all four radii fall at once (up to 780 km): the cloud
that covers the centre has most of its area outside a circle of r_out = 640 km.
Two safeguards were added as options, to be measured before choosing values:
`search.keep_center_cloud` (the cloud covering the centre always counts) and
`search.min_inside_area_km2` (a cloud also counts with that much area inside the
circle, whatever its share).

**Decision:** pending (rerun with the safeguards and inspect figures).
