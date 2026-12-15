# Measured effect of each change (base: `legacy_v23`)

Tables produced by `scripts/compare_configs.py`; jumps explained with
`scripts/explain_fix_change.py`. Differences are new − base.

## Summary: all adopted changes against `legacy_v23` (2026-12-07)

Cumulative run of `scripts/compare_configs.py --cumulative` with the changes
adopted so far, each applied on top of the previous one (base with
`search.min_inside_area_km2=5000` and `search.keep_center_cloud=true`, which do
nothing while `search.min_inside_fraction` is 0). Sample: the 60 regression
fixes (Alex 2010, John 2024). Per-fix differences in
`outputs/diagnostics/impact_20261207_151837_per_fix.csv`.

| step | change | mean_diff Rp (km) | mean_abs_diff Rp (km) | fixes changed (%) |
|---|---|---|---|---|
| V1 | `ir.grid: file` | +0.3 | 1.5 | 100 |
| V2 | `distance.method: geodesic` | −23.6 | 23.6 | 100 |
| V2 | `search.circle: geodesic` | +19.5 | 19.5 | 67 |
| V3 | `itcz.lat_max_deg: 10.0` | +20.7 | 20.7 | 40 |
| V3b | `search.min_inside_fraction: 0.25` (provisional) | −30.2 | 30.2 | 37 |
| V3c | `itcz.north_branch: false` | +25.1 | 25.5 | 50 |
| | **all, against `legacy_v23`** | **+11.6** | **50.3** | **100** |

| variable | fixes | mean_diff | mean_abs_diff | max_abs_diff | pct_changed | missing_changed |
|---|---|---|---|---|---|---|
| r_ne | 60 | -39.447 | 61.618 | 478.120 | 100.000 | 0 |
| r_nw | 60 | -24.260 | 41.156 | 494.420 | 100.000 | 0 |
| r_sw | 60 | 86.849 | 111.988 | 851.760 | 100.000 | 0 |
| r_se | 60 | 23.440 | 56.720 | 588.980 | 100.000 | 0 |
| r_mean | 60 | 11.647 | 50.327 | 341.460 | 100.000 | 0 |
| asymmetry | 60 | 0.017 | 0.063 | 0.260 | 90.000 | 0 |
| dispersion | 60 | 0.005 | 0.016 | 0.080 | 76.667 | 0 |
| solidity | 60 | -0.006 | 0.016 | 0.100 | 66.667 | 0 |

The step means add up to the total (+11.6 km) by construction: every step is
evaluated on the same 60 fixes and no fix gains or loses radii
(`missing_changed` = 0), so the mean of the summed differences is the sum of the
means. This is a bookkeeping identity, not a check of the method.

The mean absolute differences do not add up: the steps sum to 121 km of
movement in Rp, but the net change per fix is 50 km. More than half of what the
individual steps move cancels within the same fix (mainly the geodesic circle
and the two ITCZ changes adding southern cloud, and the inside-fraction rule
removing part of it). The small net mean therefore hides a typical change of
50 km per fix (maximum 341 km); v3 is not "2.3 plus 12 km".

The change is a redistribution between quadrants. The northern radii shrink
(NE −39 km, NW −24 km), mostly from the geodesic distance, which removes the
overestimate of zonal distances of the planar degree metric. The southern radii
grow (SW +87 km, SE +23 km), from the geodesic circle, the ITCZ limit at 10°N
and the removal of the north branch, partly offset by the inside-fraction rule.
Asymmetry rises by 0.017 on average.

By storm, the net change of Rp per fix is +14.2 km on average in Alex 2010
(mean absolute 54.4 km, from −139.9 to +341.5 km) and +8.8 km in John 2024
(45.6 km, from −142.6 to +157.7 km).

Caveats. Two storms only, both at low latitude and close to the ITCZ, where V3
and V3c act most; for storms north of about 25°N the ITCZ steps will matter
less and the geodesic distance more, so the sign of the net mean may differ
there (confidence that +12 km carries over to the database: 0.3). The V3b
values are provisional. A season per basin (V9 sample) is needed before
quoting a database-wide effect.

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

## V3b. Rule for clouds that touch the search circle (2026-12-07)

2.3 counts a cloud, whole, as soon as it touches the search circle, so a few
kilometres at the edge decide whether a cloud hundreds of kilometres long enters
(V2). Version 3 asks for a substantial part of the cloud to be inside: a cloud
counts, still whole, if at least `search.min_inside_fraction` of its area is
inside the circle, or at least `search.min_inside_area_km2` of it, or it covers
the storm centre (`search.keep_center_cloud`). Base: `legacy_v23` with V1, V2 and
V3 adopted. Each value against that base.

### Share of area only

| `min_inside_fraction` | Rp mean diff (km) | fixes with Rp changed | largest Rp drop (km) |
|---|---|---|---|
| 0.10 | −31.9 | 17 / 60 | 352 |
| 0.25 | −54.0 | 28 / 60 | 488 |
| 0.50 | −84.0 | 39 / 60 | 515 |

A share alone removes large cloud masses that are mostly outside the circle even
when they are substantially inside it (Alex 2010 fix 1 with 0.5: all four radii
fall, Rp −515 km).

### With the safeguards

`keep_center_cloud: true` changed nothing in the 60 fixes (no removed cloud
covered the centre); it is kept as protection. Adding `min_inside_area_km2: 5000`:

| `min_inside_fraction` | Rp mean diff (km) | fixes with Rp changed | largest Rp drop (km) |
|---|---|---|---|
| 0.10 | −25.0 | 16 / 60 | 234 |
| 0.25 | −30.2 | 22 / 60 | 234 |
| 0.50 | −36.5 | 27 / 60 | 234 |

Full tables: `outputs/diagnostics/impact_20261207_145824.md` and
`impact_20261207_145850.md`.

### What the rule removes (figures by `scripts/plot_fix.py`, value 0.25)

- John 2024 fix 2 (12.5°N): ITCZ convection at 7.5-8.3°N that survived inside
  the ITCZ notch and touched the circle with its northern edge; r_se 769 → 243 km.
- Alex 2010 fix 24 (mature hurricane in the Gulf): a band of convection along the
  coast of Guerrero and Oaxaca, separated from Alex by land; r_sw 1103 → 807 km.
- John 2024 fix 22: unchanged; the cloud over Veracruz that sets r_ne (827 km)
  has more than 25 % of its area inside the circle. Whether it belongs to John
  is a limit of the method that the rule does not address.
- Alex 2010 fix 1 (genesis, disorganised): two large masses (eastern Caribbean;
  Yucatán-Belize) are removed and the radii fall by about 500 km. At this stage
  no geometric rule can tell which convection belongs to the storm; such fixes
  should be flagged rather than decided by the rule.

**Decision:** adopted with `min_inside_fraction: 0.25`, `min_inside_area_km2:
5000` and `keep_center_cloud: true` (provisional: to be checked on a larger
sample before production).

## V3c. ITCZ cut when the search circle misses the band

The figure of Alex 2010 fix 24 shows the second branch of the 2.3 castle: with
the storm north of the band and a circle that does not reach it, 2.3 still
removes the band raised by 0.1° plus a column below the storm up to the southern
edge of the circle, truncating clouds there (flat edge at 16.3°N) although there
is no ITCZ to remove. `itcz.north_branch: false` (version 3) removes nothing in
that case.

Base: `legacy_v23` with V1, V2, V3 and V3b adopted.

| variable | fixes | mean_diff | mean_abs_diff | max_abs_diff | pct_changed | missing_changed |
|---|---|---|---|---|---|---|
| r_ne | 60 | 1.452 | 1.452 | 43.390 | 8.333 | 0 |
| r_nw | 60 | 1.518 | 1.518 | 42.920 | 15.000 | 0 |
| r_sw | 60 | 60.229 | 60.229 | 862.160 | 28.333 | 0 |
| r_se | 60 | 36.999 | 38.877 | 598.440 | 33.333 | 0 |
| r_mean | 60 | 25.050 | 25.519 | 365.530 | 50.000 | 0 |
| asymmetry | 60 | 0.015 | 0.027 | 0.300 | 30.000 | 0 |
| dispersion | 60 | -0.000 | 0.009 | 0.120 | 33.333 | 0 |
| solidity | 60 | -0.005 | 0.006 | 0.050 | 26.667 | 0 |

With the band at 10°N the branch is used often: the search circle of Alex 2010
(16-24°N, r_out 640-850 km) ends between 10 and 17°N and misses the band in most
fixes, so 22 of 32 fixes change (Rp +41.5 km on average); in John 2024 the 8
fixes at 16.8-18.3°N, whose circle ends at 10.1-11.7°N (Rp +6.2 km). Without
the cut, clouds south of the storm keep their real shape: in Alex 2010 fix 24
the band over the Isthmus of Tehuantepec, previously cut flat at 16.3°N, sets
r_sw = 887 km (807) and r_se = 915 km (862); the convection over Guerrero stays
out through the V3b rule. One radius decreases (John 2024 fix 27, r_se −56 km):
the untruncated cloud is larger, its share inside the circle falls below 25 %
and it no longer counts.

**Decision:** adopted (there is no ITCZ to remove when the circle does not reach
the band).

## V4. Segmentation (2026-12-07)

Base: `legacy_v23` with every change adopted so far (V1-V3c); each option is
compared with that same base (not cumulative). Sample: the 60 regression fixes.

### `segmentation.drop_coldest_when_complete: false` (known issue 9)

No change in any variable of any fix. Removing the pixels at the minimum Tb of
the image only opens a hole inside a cloud, and the external contours ignore
holes; it would matter only if such a pixel lay on the edge of a cloud. Adopted
(already the value of `default.yaml`), since it removes a quirk at no cost.

### Invalid contours in 2.3 (`scripts/count_invalid_polygons.py`)

| storm | fixes | contours touching the circle | invalid | fixes with invalid | invalid and not repaired (no ITCZ cut) |
|---|---|---|---|---|---|
| AL012010 | 32 | 950 | 643 | 32 | 627 |
| john2024 | 28 | 600 | 439 | 28 | 163 |

About 70 % of the contours that touch the search circle are invalid polygons,
in every fix. The contour of OpenCV runs through the centres of the edge
pixels, so any part of a cloud one pixel wide (a filament, or two parts joined
through a corner) is traced out and back along the same line: a zero-area
spike. 2.3 repairs them with `buffer(0)` only when an ITCZ cut applies to the
fix (20 of 60 fixes); elsewhere they are measured as traced, spikes included.
The vertices of the spikes are real cloud pixels and can set a quadrant radius.

### `segmentation.polygons`

`make_valid` (contour repaired with `shapely.make_valid`, structure method):

| variable | fixes | mean_diff | mean_abs_diff | max_abs_diff | pct_changed | missing_changed |
|---|---|---|---|---|---|---|
| r_ne | 60 | -1.452 | 1.452 | 43.390 | 8.333 | 0 |
| r_nw | 60 | -1.518 | 1.518 | 42.920 | 15.000 | 0 |
| r_sw | 60 | -8.647 | 8.647 | 376.350 | 6.667 | 0 |
| r_se | 60 | -2.519 | 2.519 | 75.120 | 15.000 | 0 |
| r_mean | 60 | -3.534 | 3.534 | 112.870 | 35.000 | 0 |
| asymmetry | 60 | 0.002 | 0.007 | 0.190 | 13.333 | 0 |
| dispersion | 60 | 0.004 | 0.004 | 0.120 | 13.333 | 0 |
| solidity | 60 | 0.001 | 0.002 | 0.040 | 10.000 | 0 |

`pixel_edges` (outline of the cloud pixels, edge connectivity):

| variable | fixes | mean_diff | mean_abs_diff | max_abs_diff | pct_changed | missing_changed |
|---|---|---|---|---|---|---|
| r_ne | 60 | 5.738 | 5.754 | 142.720 | 100.000 | 0 |
| r_nw | 60 | 5.432 | 6.055 | 84.980 | 100.000 | 0 |
| r_sw | 60 | -3.188 | 13.711 | 373.600 | 100.000 | 0 |
| r_se | 60 | 10.198 | 14.255 | 279.820 | 100.000 | 0 |
| r_mean | 60 | 4.545 | 9.394 | 109.580 | 100.000 | 0 |
| asymmetry | 60 | -0.013 | 0.020 | 0.290 | 35.000 | 0 |
| dispersion | 60 | 0.003 | 0.005 | 0.020 | 41.667 | 0 |
| solidity | 60 | 0.009 | 0.012 | 0.050 | 86.667 | 0 |

`make_valid` only decreases the radii (Rp −3.5 km, 35 % of fixes): it deletes
the spikes, i.e. the one-pixel-wide filaments, so it discards cloud pixels that
the mask contains. `pixel_edges` keeps every cloud pixel with its real width;
it moves every radius outwards by about half a pixel to a pixel diagonal
(2-3 km), and Rp rises by 4.5 km on average.

Both options also change what one cloud is. In 2.3 two parts joined only
through a corner pixel form one contour, so one object for the area filter and
the inside rule of V3b. `make_valid` (a polygon touching itself at a point is
split) and `pixel_edges` (edge connectivity) make them two objects; a part that
alone is smaller than 800 km² or fails the inside rule is then dropped. This is
the likely origin of the jumps (up to 376 km in r_sw) and of the decreases
under `pixel_edges` (r_sw −3.2 km on average): not yet verified fix by fix.

Decision pending: separate the two effects with a connectivity option
(corner-joined parts kept as one object) before choosing.

## V4b. What one cloud is, and the area of a cloud (2026-12-07)

Same base as V4. `segmentation.connectivity: 8` keeps the parts of a cloud
joined through a corner pixel together (one `MultiPolygon`), as the OpenCV
contours of 2.3 do; it works with `pixel_edges` only, because `make_valid`
deletes the one-pixel links themselves.

`pixel_edges` with connectivity 8 against the base:

| variable | fixes | mean_diff | mean_abs_diff | max_abs_diff | pct_changed | missing_changed |
|---|---|---|---|---|---|---|
| r_ne | 60 | 10.543 | 10.543 | 152.460 | 100.000 | 0 |
| r_nw | 60 | 7.024 | 7.024 | 84.980 | 100.000 | 0 |
| r_sw | 60 | 1.442 | 9.964 | 255.660 | 100.000 | 0 |
| r_se | 60 | 14.309 | 14.309 | 279.820 | 100.000 | 0 |
| r_mean | 60 | 8.329 | 10.307 | 71.740 | 100.000 | 0 |
| asymmetry | 60 | -0.015 | 0.017 | 0.290 | 35.000 | 0 |
| dispersion | 60 | 0.000 | 0.007 | 0.140 | 36.667 | 0 |
| solidity | 60 | 0.009 | 0.011 | 0.050 | 86.667 | 0 |

Connectivity 4 against 8, both with `pixel_edges`:

| variable | fixes | mean_diff | mean_abs_diff | max_abs_diff | pct_changed | missing_changed |
|---|---|---|---|---|---|---|
| r_ne | 60 | -4.805 | 4.805 | 152.930 | 5.000 | 0 |
| r_nw | 60 | -1.592 | 1.592 | 49.470 | 13.333 | 0 |
| r_sw | 60 | -4.629 | 13.308 | 375.630 | 13.333 | 0 |
| r_se | 60 | -4.111 | 4.111 | 91.870 | 18.333 | 0 |
| r_mean | 60 | -3.784 | 5.866 | 112.670 | 38.333 | 0 |
| asymmetry | 60 | 0.002 | 0.007 | 0.190 | 11.667 | 0 |
| dispersion | 60 | 0.003 | 0.004 | 0.150 | 11.667 | 0 |
| solidity | 60 | 0.001 | 0.004 | 0.050 | 23.333 | 0 |

Splitting clouds at corner contacts explains the 376-km jump in r_sw of V4
(375.6 km here) and Rp −3.8 km. The two effects add up to the V4 result
(+8.3 − 3.8 = +4.5 km), as they must by construction.

With the clouds kept whole, `pixel_edges` still raises Rp by 8.3 km, more than
the half pixel of the outline (2-3 km), with jumps up to 280 km. The likely
reason is the area filter: the contour through the pixel centres encloses about
half a pixel less along the whole perimeter (a 7 x 7 pixel block, about
800 km², has a contour of 6 x 6 pixels, 27 % less), so clouds of 800-1100 km²
of pixels that 2.3 left out now count. Not verified fix by fix.

Decision. The 800 km² threshold of ROCLOUD was set on the area of the contour
through the pixel centres (confirmed by A. Pérez-Estrada, who produced the
database), and the radii are distances to that contour. The contour of OpenCV
therefore stays the definition of the cloud edge in version 3
(`segmentation.polygons: opencv_raw`, connectivity 8 implied); `make_valid`
(deletes filaments and splits clouds) and `pixel_edges` (different area and
edge) are not adopted. The dependence on `buffer(0)` and the GEOS version comes
only from the ITCZ cut, which is addressed in V4c.

## V4c. ITCZ cut on the pixels (2026-12-07)

Same base as V4 (2.3 with V1-V3c, contour of OpenCV, ITCZ cut by geometric
difference). `itcz.cut_method: pixels` clears the cloud pixels whose centre lies
in the ITCZ area before the contours are traced, instead of cutting the
polygons; there is no geometric difference and no `buffer(0)`.

| variable | fixes | mean_diff | mean_abs_diff | max_abs_diff | pct_changed | missing_changed |
|---|---|---|---|---|---|---|
| r_ne | 60 | -3.687 | 5.897 | 287.510 | 6.667 | 0 |
| r_nw | 60 | 1.089 | 1.089 | 46.220 | 5.000 | 0 |
| r_sw | 60 | -3.632 | 4.975 | 258.210 | 10.000 | 0 |
| r_se | 60 | -0.028 | 0.196 | 5.020 | 6.667 | 0 |
| r_mean | 60 | -1.564 | 2.634 | 64.560 | 18.333 | 0 |
| asymmetry | 60 | 0.000 | 0.004 | 0.110 | 11.667 | 0 |
| dispersion | 60 | -0.002 | 0.003 | 0.150 | 6.667 | 0 |
| solidity | 60 | 0.001 | 0.001 | 0.040 | 5.000 | 0 |

Rp changes in 11 of 60 fixes, all among the 20 with an ITCZ cut; the other 40
are identical. `scripts/explain_fix_change.py` on the four largest changes
(John 2024 fixes 8, 9, 19 and 3) shows three mechanisms, all due to the repair
that the geometric cut implied:

- Filaments kept. The geometric cut repaired every invalid contour of the fix
  with `buffer(0)`, which deletes the one-pixel filaments; on the pixels they
  stay, as in the fixes without a cut. Fix 3: no cloud enters or leaves, the
  NE radius grows 19.7 km to the tip of a filament.
- Clouds no longer split at corner links. `buffer(0)` split clouds joined
  through a corner pixel into separate objects; on the pixels they stay one
  cloud, the definition of 2.3 everywhere else. Fix 19: a part of 677 km²
  (dropped by the 800 km² filter) is joined to its cloud (1379 km²), NE +43 km.
  Fix 8: a part with 31 % of its area inside the search circle belongs to a
  cloud with only 3 % inside, and the inside rule of V3b now drops it, SW
  −258 km.
- Threshold edge of the inside rule. Fix 9: a cloud with 0.24 of its area
  inside (minimum 0.25) is dropped, NE −288 km; the cut moves its area by a few
  pixels.

Decision: adopted (`itcz.cut_method: pixels` in `default.yaml`). Every fix now
uses the same cloud of 2.3 (OpenCV contour, corner links and filaments
included), whether or not the ITCZ is cut, and no step of the pipeline repairs
polygons, so the result no longer depends on the GEOS version. Fix 9 is a
reminder that the provisional V3b threshold creates cliffs; to be checked on the
larger sample.

### V4 summary

| option | value in version 3 | effect on Rp (60 fixes) |
|---|---|---|
| `segmentation.drop_coldest_when_complete` | `false` | none |
| `segmentation.polygons` | `opencv_raw` (contour of 2.3) | none (`make_valid` and `pixel_edges` measured, not adopted) |
| `segmentation.connectivity` | `8` | none (implied by the contour) |
| `itcz.cut_method` | `pixels` | −1.6 km on average, 11 fixes |

## V5. Metrics (2026-12-07)

Base: `legacy_v23` with every change adopted in V1-V4. Changes applied one after
another (`--cumulative`); the radii do not change in any step.

| step | option | variable that changes | mean_diff | mean_abs_diff | max_abs_diff | pct_changed |
|---|---|---|---|---|---|---|
| 1 | `metrics.missing_quadrant_radius: r_out` | none | 0 | 0 | 0 | 0 |
| 2 | `metrics.asymmetry_quadrants: valid` | none | 0 | 0 | 0 | 0 |
| 3 | `metrics.dispersion_denominator: r_out` | D | +0.089 | 0.100 | 0.490 | 100 |
| 4 | `metrics.solidity_denominator: convex_hull` | S | +0.147 | 0.147 | 0.360 | 100 |

Values over the 60 fixes, ROCLOUD 2.3 (`legacy_v23`) against version 3 (V1-V5):

| | Rp 2.3 | Rp v3 | A 2.3 | A v3 | D 2.3 | D v3 | S 2.3 | S v3 |
|---|---|---|---|---|---|---|---|---|
| mean | 783.92 | 794.00 | 0.37 | 0.39 | 0.39 | 0.48 | 0.27 | 0.41 |
| std | 137.69 | 164.64 | 0.15 | 0.15 | 0.13 | 0.20 | 0.09 | 0.13 |
| min | 443.59 | 436.03 | 0.08 | 0.04 | 0.11 | 0.14 | 0.10 | 0.14 |
| median | 797.92 | 799.88 | 0.40 | 0.40 | 0.38 | 0.45 | 0.26 | 0.42 |
| max | 1076.93 | 1255.42 | 0.71 | 0.72 | 0.67 | 1.04 | 0.54 | 0.85 |

Missing quadrants. In all 60 fixes the four quadrants have cloud
(`n_quadrants` = 4, `radius_source` = `CCCC`), so filling with r_out and A over
valid quadrants change nothing here; both are checked by unit tests and will be
exercised by the larger sample (genesis, weak storms, fixes near the edges of
the domain). Decision (A. Pérez-Estrada): a quadrant without cloud takes the
outer radius of the wind profile when the image was processed; Rp and A use the
filled radii; the database gets `n_quadrants` and `radius_source` after the RPB
columns (168 characters per record). The fill value is r_out of the track file
until V6 replaces it with the W06 radius of ITCHI.

Dispersion over r_out, a single search radius for every cloud as in Zick and
Matyas (2016), instead of the radius of the quadrant of each cloud. D rises
(mean 0.39 to 0.48) because r_out is usually smaller than the quadrant radius:
clouds that touch the search circle count whole. For the same reason D can
exceed 1 (2 of 60 fixes, maximum 1.04): most of the cloud area lies beyond
r_out. D is not clipped; a value above 1 is information, not an error.

Solidity over the convex hull of all the clouds of the fix (Zhou and Matyas
2021, the reference given for S in the 2024 article, following AghaKouchak et
al. 2011), computed in a Lambert azimuthal equal-area projection centred on the
storm. The polygon of four arcs of 2.3 reaches the largest radius of each
quadrant even where there is no cloud, so it is larger than the hull and S
rises (mean 0.27 to 0.41, range 0.14-0.85).

Adopted. References:

- Zick, S. E., and C. J. Matyas, 2016: A shape metric methodology for studying
  the evolving geometries of synoptic-scale precipitation patterns in tropical
  cyclones. Ann. Am. Assoc. Geogr., 106, 1217-1235,
  https://doi.org/10.1080/24694452.2016.1206460
- Zhou, Y., and C. J. Matyas, 2021: Regionalization of precipitation associated
  with tropical cyclones using spatial metrics and satellite precipitation.
  GIScience & Remote Sensing, 58, 542-561,
  https://doi.org/10.1080/15481603.2021.1908675

## V6. Outer radius from the W06 profile (2026-12-07)

Base: `legacy_v23` with V1-V5. `outer_radius.source: w06` computes r_out (the
search radius, the fill of empty quadrants and the denominator of D) from the
maximum wind and latitude of each fix with the W06 profile in the PA21
configuration, the same code as R_W06 in ITCHI; `track` reads it from the track
file as 2.3.

| variable | fixes | mean_diff | mean_abs_diff | max_abs_diff | pct_changed | missing_changed |
|---|---|---|---|---|---|---|
| r_out_km | 60 | -0.518 | 1.022 | 3.210 | 100.000 | 0 |
| r_ne | 60 | 0.000 | 0.000 | 0.000 | 0.000 | 0 |
| r_nw | 60 | 0.000 | 0.000 | 0.000 | 0.000 | 0 |
| r_sw | 60 | 0.000 | 0.000 | 0.000 | 0.000 | 0 |
| r_se | 60 | 0.000 | 0.000 | 0.000 | 0.000 | 0 |
| r_mean | 60 | 0.000 | 0.000 | 0.000 | 0.000 | 0 |
| asymmetry | 60 | 0.000 | 0.000 | 0.000 | 0.000 | 0 |
| dispersion | 60 | 0.000 | 0.000 | 0.010 | 5.000 | 0 |
| solidity | 60 | -0.000 | 0.000 | 0.010 | 1.667 | 0 |
| n_quadrants | 60 | 0.000 | 0.000 | 0.000 | 0.000 | 0 |

The r_out of both track files is already R_W06 to within 3.2 km: the PA21 file
of Alex 2010 (2000-2020, column TCOR; mean −0.2 km) and the file of the 2025
extension for John 2024 (2021-2024; mean −0.9 km). The remaining difference
does not vanish with the Rmax variant, the transition width or the condition
at Rmax and is attributed to how the maximum wind was rounded in those files
(PA21 stores km/h as kt × 1.85). No radius changes; D moves by 0.01 in 3 fixes
(its denominator) and S by 0.01 in one fix.

The inhomogeneity between 2000-2020 and 2021-2024 expected in the roadmap is
therefore small for the outer radius itself (at least for these two storms).
What V6 removes is the dependence on those files: r_out is computed the same
way for every year from any track source, which allows production from 1998
with IBTrACS (`read_ibtracs`). Adopted (`outer_radius.source: w06`).

## V7. Whole track: windows, azimuth quadrants, selection of 2.3 (2026-12-14)

Version 3 now reads IBTrACS (`read_ibtracs`), selects storms with the criterion
of the 2.3 database (at least 3 fixes in 130-60W, 10-35N; track cut before its
first fix north of 35N), takes r_out from W06, reads a window of r_out + 10°
around each fix from MERGIR (only its cloud mask is stored, about 31 kB per
fix) and assigns quadrants by geodesic azimuth. Size of the production run
1998-2025: NA 342 storms, 8 523 fixes; EP 486 storms, 13 303 fixes.

Three known storms against the published 2.3 database (`compare_with_v23.py`,
mean v3 - 2.3 over the fixes in both):

| storm | fixes | Rp | r_ne | r_nw | r_sw | r_se | A | D | S |
|---|---|---|---|---|---|---|---|---|---|
| AL012010 Alex | 32 | +14.9 | -50.6 | -30.5 | +93.4 | +47.2 | +0.03 | +0.13 | +0.11 |
| EP202015 Patricia | 19 | +130.5 | -10.0 | +113.0 | +342.3 | +76.8 | +0.11 | +0.22 | +0.13 |
| EP102024 John | 24 (not in the 2.3 database) | | | | | | | | |

Alex reproduces the balance of V1-V6 on the regression sample (Rp +14.2 km;
largest change 28 Jun 12 UTC, +341 km, the same fix): the window, the azimuth
quadrants and the wider ITCZ band barely change it. Patricia (14-20N, close to
the coast of Mexico) grows mainly to the SW: 2.3 cut the ITCZ at 15N with the
north branch, removing the cloud south of the storm outside the notch, while
version 3 cuts at 10N (V3, V3c). Explanation accepted by A. Pérez-Estrada (the
extra size lies over the ocean); the step-by-step decomposition of Patricia
(`compare_configs.py --cumulative --storms EP202015`) is still to be run.
Caveat: in October the EP ITCZ can lie between 10 and 12N, so part of the
cloud now counted south of such storms may be ITCZ convection; the V3b inside
rule limits it but does not remove it.

## V8. Radius of the precipitation band, RPB (2026-12-14)

`RORB.py` of 2.3 ported to the package (`rocloud.rpb`, `rocloud.imerg`) with the
options of version 3. Rain is the mean IMERG Final V07 rate over the hour
centred on the fix (`rpb.time_window: hour_centered`; 2.3 took the half hour
that starts at the fix, from IMERG V06B) of at least 2.5 mm/h; a rain region
counts if it touches the area of the ROCLOUD radii of the same fix (four
geodesic arcs), as in 2.3. Each IMERG granule already holds the mean rate of
its half hour, so the two half hours are averaged, not added. IMERG V07 Final
covers 2000-06-01 to 2025-09-30 (production of V07 Final ended there; V08
Final is not yet published): 1998 to May 2000 and October-November 2025 have
no RPB (`rpb.first_date`, `rpb.last_date`).

Check on Alex 2010 (IBTrACS input, all of version 3): RPB in 32 of 32 fixes,
no error. In the first fix the RPB mean (1489 km) is twice the ROCLOUD mean
(705 km): a rain region that touches the ROCLOUD area counts whole. The option
`rpb.min_inside_fraction` applies the inside rule of V3b to rain regions. It
stays at 0, as in 2.3: over the whole database (V9) the RPB mean is 0.74 Rp
(median; 0.55-0.90 between quartiles) and exceeds 1.5 Rp in only 1.9 % of the
fixes, so the cases like Alex's first fix are rare. Differences with the RPB of
the 2.3 database mix three changes (IMERG V06B vs V07, time window, ROCLOUD
area); they are given in V9.

## V9. Production 1998-2025 (2026-12-14/15)

Selection: NA 342 storms, 8 523 fixes; EP 486 storms, 13 303 fixes (6 storms
that cross between basins counted in both files, see below). Images are
read as windows from Earthdata and only their masks are stored (about 31 kB
per fix for the cloud masks). Reading each window with one DAP4 request
(`rocloud.dap`) instead of opening the granule with netCDF-C gave identical
values (same 846 x 984 window of MERGIR, same IMERG maximum) and raised the
rate from about 16 to 21 fixes per minute for the IR (4 processes) and from 10
to 57 for IMERG (3 processes). Opening granules with netCDF-C under load failed
intermittently with HTTP 401 inside the OPeNDAP service (reading the DMR++);
reads are retried 5 times. Two runs stopped with every worker waiting on a
request that never answered; since then a watchdog stops a pool where no fix
finishes in 10 minutes (`run.stall_timeout_s`) and records its fixes as
stalled. The downloads ended on 2026-12-15 (cloud masks about 25 kB, rain
masks about 7 kB per fix; under 1 GB in all).

Two corrections came out of the quality control of the first complete run:
IMERG V07 Final ends on 2025-09-30 (production stopped; V08 Final is not yet
published), so October-November 2025 have no RPB instead of an HTTP 404 error
(`rpb.last_date`); and 6 storms that cross between the Atlantic and the
eastern Pacific (AL102010, AL172003, AL162016, AL022022, AL132022, EP022013)
are in both IBTrACS basin files and were processed twice (191 duplicated
fixes); they are now read once (`cli.drop_seen`).

Final run (`configs/default.yaml`, from the masks; `scripts/qc_run.py`):

| | All | NA | EP |
|---|---|---|---|
| storms | 822 | 341 | 481 (1 CP) |
| fixes | 21 635 | 8 512 | 13 123 |
| fixes with ROCLOUD radii | 21 593 (99.8 %) | 8 512 | 13 081 |
| failed fixes | 42 | 0 | 42 |
| fixes with >= 1 quadrant W / all four W | 5 820 / 1 734 | 1 583 / 64 | 4 237 / 1 670 |
| clouds at the window edge | 51 (0.2 %) | 30 | 21 |
| D > 1 | 562 | 197 | 365 |
| Rp median (5-95 %), km | 620 (292-909) | 631 (327-933) | 615 (264-886) |
| fixes that can have RPB / with RPB | 20 143 / 17 084 | 7 914 / 7 629 | 12 229 / 9 455 |
| RPB / Rp median (5-95 %) | 0.74 (0.32-1.23) | 0.73 (0.35-1.18) | 0.74 (0.30-1.27) |

The 42 failed fixes (7 EP storms of 1999-2023) are GEOS topology errors at
longitudes beyond 165W or 175E: their window crosses the antimeridian. They are
documented as a limitation of 3.0.0. Quadrants without cloud follow intensity:
at least one W quadrant in 48.5 % of the TD fixes, 21.3 % of the TS fixes and
2.1 % of the hurricane fixes; the four W (no cloud at all, Rp = r_out) are
mostly eastern Pacific depressions (1 496 of 1 734).

Comparison with the published 2.3 database (2000-2020, `read_database`, pairs
by storm and fix time): 521 of its 527 storms are in version 3, which adds 103
storms in those years. In the shared storms 11 491 fixes are in both, 290 only
in 2.3 (latitudes 6.5-34.8N) and 2 385 only in version 3 (whole tracks).

| variable | pairs | mean v3 - 2.3 | median | mean abs. diff. | r |
|---|---|---|---|---|---|
| Rp (km) | 11 491 | +6.6 | -6.6 | 57.8 | 0.87 |
| A | 11 491 | -0.09 | 0.00 | 0.14 | 0.49 |
| D | 11 460 | 0.00 | -0.01 | 0.14 | 0.62 |
| S | 11 460 | +0.17 | +0.14 | 0.17 | 0.68 |
| RPB mean (km) | 10 118 | +10.8 | -8.1 | 115.7 | 0.74 |

Rp keeps the 2.3 values without bias (r = 0.87): the changes of V1-V7 move
single fixes (Patricia, Debby 2012 north of 25N) but not the sample. A changes
most (quadrants by azimuth and filled empty quadrants), S rises by 0.17 (convex
hull of all the clouds, V5) and RPB scatters around the 2.3 values (V8). Of the 6 storms of 2.3 that are not in version 3, two are the same
system under another identifier, now read as one whole track from IBTrACS:
EP222016 (the Pacific part of Otto, AL162016) and EP112010 (Eleven-E, which
became Hermine, AL102010). The other four (Andrea 2007, Alvin 2013, Guillermo
2015, Polo 2008) do not pass the selection with the IBTrACS fixes; probably
fewer than 3 fixes inside 10-35N, 130-60W for the three Pacific storms, which
stay near or south of 10N, and for Andrea a track that starts north of 35N and
is cut whole (not verified fix by fix). The 103 new storms of 2000-2020 meet the selection of the box but
were not in the 2.3 lists: 14 never passed depression stage and 46 reached
hurricane intensity, many of them Atlantic storms that recurve near Bermuda
(e.g. AL112010) without approaching the Middle Americas. The selection of the
box is kept (it is the one reported in the article); users who need the storms
that affected the region filter by position.

