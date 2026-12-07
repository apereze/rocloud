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
