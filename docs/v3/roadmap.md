# Road to ROCLOUD 3.0.0

Rule: every change of method is an option of the configuration, implemented
on its own and measured against `legacy_v23` with `scripts/compare_configs.py`
before the next one starts. The tables go to `docs/v3/impacts.md`, so every
difference between ROCLOUD 3 and the 2024 database can be traced to a change
and sized. Work happens on the branch `v3`, one step per commit.

Status on 2026-12-14: V1-V8 implemented and adopted (measured effects in
`impacts.md`); V9 in production. Final values of every option are those of
`configs/default.yaml`.

| Step | Change | Option(s) | Expected effect |
|---|---|---|---|
| V1 | Tool to measure changes; coordinates of the image instead of the fixed grid of `convcoor`; nearest half-hour image | `ir.grid: file`, `ir.time_rule: nearest_half_hour` | 1-2 km, up to one pixel towards 10°W; none for fixes on the hour |
| V2 | Geodesic distances and search circle | `distance.method`, `search.circle: geodesic` | zonal radii about 10 % smaller at 25°N |
| V3 | ITCZ band 0-10°N, as in the article | `itcz.lat_max_deg: 10` | only fixes south of about 20°N |
| V3b | A cloud counts (whole) only if a minimum share of its area lies inside the search circle; figure of one fix to choose the value | `search.min_inside_fraction` | removes clouds that barely touch the circle; reduces the sensitivity to its edge |
| V3c | No ITCZ cut when the search circle does not reach the band (second branch of the 2.3 castle) | `itcz.north_branch: false` | only fixes far north of the band whose clouds reach below the circle |
| V4 | Clean segmentation: no coldest-pixel quirk, valid polygons without `buffer(0)` | `segmentation.*` | small; removes the dependence on the GEOS version |
| V5 | Metrics: A over valid quadrants, D over r_out, S over the convex hull; new r_eq, cloud_fraction, clip_fraction, n_quadrants, qc_flag | `metrics.*` | A, D and S change definition |
| V6 | Outer radius from the ITCHI W06 profile (IBTrACS), the same for every year | `outer_radius` | removes the 2000-2020 / 2021-2024 inhomogeneity |
| V7 | Whole track: quadrants by azimuth, IR window around the storm, no 35°N cut, quality flags | `quadrants`, `ir.crop` | more fixes per storm |
| V8 | RPB with IMERG V07 | `rpb` | fills the five RPB columns |
| V9 | Production from 1998, basin database, Zenodo | | tag `v3.0.0` |

How to measure a change:

```bash
python scripts/compare_configs.py --change ir.grid=file
python scripts/compare_configs.py --cumulative --change ir.grid=file \
    --change itcz.lat_max_deg=10.0
```

Each variable gets: fixes compared, mean difference (new − base), mean and
maximum absolute difference, share of fixes that change by more than 0.005 and
fixes whose missing status changes. The two regression storms are the default
sample; from V2 on, a larger sample (a whole season per basin) should be added.

## After 3.0.0

- Windows that cross the antimeridian (42 fixes of 7 eastern Pacific storms
  fail with GEOS topology errors west of 165W).
- `scripts/mask_status.py` looks for masks at the fix time; special records off
  the half hour are stored at the time of their image, so they look missing.
- One process pool per storm logs in to Earthdata again for every storm; reuse
  the pool across storms.
- Storms whose track starts north of 35N and then moves south lose the whole
  track with the cut at the first fix north of 35N (probably Andrea 2007); decide
  whether the cut should apply only after the storm has been in the box.
- `n_edge_clouds` as a column of the database; a log line for window mode
  instead of "0 images".
