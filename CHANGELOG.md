# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/).

## [Unreleased]

### Changed

- `docs/v3/impacts.md` rewritten as a summary for users (what changed from
  2.3, why, and how much it matters); the step-by-step record stays in the
  history of the repository and in the archive of 3.0.0 on Zenodo.
- Software DOI (10.5281/zenodo.25255323) in the README, `CITATION.cff` and the
  database README.

- Database version 3 on Mendeley Data (doi:10.17632/5bpzbwhynd.3, CC BY 4.0)
  in the README and `CITATION.cff`.

### Removed

- `docs/v3/roadmap.md` and `docs/v3/release.md` (working plans of 3.0.0).
- One-off diagnostics of the construction of 3.0.0: `scripts/compare_ir_crop.py`,
  `scripts/count_invalid_polygons.py`, `scripts/inspect_imerg.py`,
  `scripts/inspect_mergir_grid.py`, `scripts/test_imerg_access.py`, and the
  experiments `configs/experiments/rpb_half_hour.yaml` and
  `rpb_three_hours.yaml` (time windows of RPB measured and not adopted).

## [3.0.0] - 2026-12-15

ROCLOUD 3: whole IBTrACS tracks (1998-2025, storms with at least 3 fixes in
130-60W, 10-35N, cut before the first fix north of 35N), outer radius from the
Willoughby et al. (2006) wind profile, image windows read from Earthdata (DAP4)
with only their masks stored, geodesic distances, ITCZ band 0-10N on the
pixels, inside rule, quadrants by azimuth, empty quadrants filled with r_out,
D over r_out, S over the convex hull of the clouds, RPB from IMERG V07 Final
(hour centred on the fix, June 2000 to September 2025), records of 168
characters. Database version 3: 822 storms, 21 635 fixes. Each change is
measured against 2.3 in `docs/v3/impacts.md`;
`configs/experiments/legacy_v23.yaml` still reproduces the published 2.3
database.

### Added

- `scripts/compare_configs.py`: effect of configuration changes with respect to
  a base configuration, per variable, on the regression storms or any tracks.
- `docs/v3/roadmap.md` (steps V1-V9 towards 3.0.0) and `docs/v3/impacts.md`
  (measured effect of each change).
- `scripts/explain_fix_change.py`: why a change moves one fix (clouds that enter
  or leave and the threshold responsible; vertex that sets each radius and its
  distance to the quadrant boundaries).
- V1 measured: `ir.grid: file` moves 95 % of the quadrant radii by less than
  3.2 km; 3 of 60 fixes jump (up to 206 km) because a vertex crosses the
  parallel of the centre (quadrant-boundary sensitivity of the method).
  `ir.time_rule: nearest_half_hour` changes nothing for fixes on the hour.
- `rocloud.geodesy` and option `distance.method: geodesic` / `search.circle:
  geodesic` (V2): WGS84 distances for the quadrant radii and for r_centroid in D,
  geodesic search circle (its extent sizes the ITCZ notch) and geodesic arcs for
  S. `scripts/compare_configs.py --cumulative` now reports the effect of each
  step against the previous one.
- V2 measured: geodesic distances shrink Rp by 24 km on average; the geodesic
  circle (the 2.3 "circle" was an ellipse 2-9 % narrower east-west) admits more
  clouds through the circle edge and the ITCZ notch and raises Rp by 19 km, with
  jumps up to 526 km in single radii; together Rp −3.9 km on average, mean
  |ΔRp| 30 km. `explain_fix_change.py` gains `--set` and works with invalid
  contours.
- Option `search.min_inside_fraction` (V3b): a cloud counts, whole, only if at
  least that share of its geodesic area lies inside the search circle (0 = 2.3).
  Every cloud carries `inside_fraction`. `cloud_polygons(..., return_stages=True)`
  returns the intermediate polygons; `explain_fix_change.py` uses them and
  reports the new reason `fraction`. `scripts/plot_fix.py` draws one fix (IR,
  circle, ITCZ area, clouds kept and left out, radii), one or two panels.
  Numeric options are range-checked (`RANGES` in `rocloud.config`).
- V3 measured and adopted: ITCZ band 0-10°N raises Rp by 21 km on average
  (39 km in John 2024, 5 km in Alex 2010).
- V3b: a share of area alone removes the main cloud of the storm when it is much
  larger than the circle (Alex 2010 fix 1: Rp −515 km with 0.5). New options
  `search.keep_center_cloud` and `search.min_inside_area_km2` relax the rule
  (a cloud counts if it meets the share, or the area inside, or covers the
  centre); clouds carry `inside_area_km2` and `contains_center`.
  `plot_fix.py` fixed (no `equals` predicate in `STRtree`): the segmentation
  stages now include which polygons are kept.
- V3b adopted (provisional): `search.min_inside_fraction: 0.25`,
  `min_inside_area_km2: 5000`, `keep_center_cloud: true` in `default.yaml`
  (Rp −30 km on average against V1-V3; removes ITCZ and land convection that
  barely touches the circle; genesis fixes remain ambiguous). `legacy_v23.yaml`
  sets the three options explicitly to the 2.3 behaviour.
- Option `itcz.north_branch` (V3c): `false` in version 3 skips the second branch
  of the 2.3 castle (cut at the band + 0.1° and a column below the storm when the
  search circle does not reach the band); `true` in `legacy_v23`.
- V3c measured and adopted: Rp +25 km on average (Alex 2010 +41.5 km, 22 of 32
  fixes; John 2024 +6.2 km, the 8 fixes whose circle ends just north of 10°N).
- Balance of V1-V3c against `legacy_v23` at the top of `docs/v3/impacts.md`:
  Rp +11.6 km on average but 50 km per fix in absolute value; northern radii
  shrink, southern radii grow.
- Option `segmentation.polygons` (V4): `opencv_raw` (2.3, contour as traced),
  `make_valid` (the contour repaired at once with `shapely.make_valid`,
  structure method) and `pixel_edges` (outline of the cloud pixels with
  `rasterio.features.shapes`, valid by construction; needs `ir.grid: file`).
  New dependency `rasterio`; shapely >= 2.1. `rocloud.config` checks option
  combinations (`COMPATIBLE`). `scripts/count_invalid_polygons.py` counts the
  invalid contours per fix and whether the ITCZ cut repairs them.
- V4 measured: `drop_coldest_when_complete: false` changes nothing (adopted).
  About 70 % of the OpenCV contours touching the search circle are invalid
  (one-pixel filaments traced out and back); 2.3 repairs them only in fixes with
  an ITCZ cut. `make_valid` drops those filaments (Rp −3.5 km); `pixel_edges`
  keeps every cloud pixel (Rp +4.5 km). Both split clouds joined through a
  corner; decision pending.
- Option `segmentation.connectivity` (V4b, `pixel_edges`; `make_valid` needs `4`,
  since removing the spikes deletes the one-pixel links between the parts):
  `8` (as 2.3) keeps polygons that touch at a point, i.e. parts joined through a
  corner pixel, as one cloud (`MultiPolygon`) for the area filter and the inside
  rule, before and after the ITCZ cut; `4` makes every polygon a cloud.
  `explain_fix_change.py` reads the vertices of every part.
- V4b measured: with connectivity 8, `pixel_edges` raises Rp by 8.3 km;
  splitting at corners (connectivity 4) lowers it by 3.8 km and causes the
  376-km jump of V4. Decision: the 800 km² threshold and the radii of ROCLOUD
  refer to the contour through the pixel centres, so `opencv_raw` stays the
  cloud edge of version 3; `make_valid` and `pixel_edges` are not adopted.
- Option `itcz.cut_method` (V4c): `polygon` (2.3, geometric difference after
  repairing every invalid contour of the fix with `buffer(0)`) or `pixels` (the
  pixels whose centre lies in the ITCZ area are cleared before the contours are
  traced: no geometric difference, no repair, no dependence on GEOS). `pixels`
  needs `ir.grid: file`.
- V4c measured and adopted: `itcz.cut_method: pixels` changes 11 of the 20 fixes
  with an ITCZ cut (Rp −1.6 km on average): filaments are kept and clouds joined
  through a corner stay whole, as in the fixes without a cut; one cloud falls
  just below the V3b threshold. V4 closed: version 3 keeps the contour of 2.3
  (`opencv_raw`, connectivity 8), without issue 9 and without polygon repair.
- V5 metrics: option `metrics.missing_quadrant_radius` (`zero` as 2.3, `r_out`:
  a quadrant without cloud takes the outer radius of the wind profile when the
  image was processed; Rp and A use the filled radii). Every fix carries
  `n_quadrants` (quadrants with cloud) and `radius_source` (`C` cloud, `W`
  wind, `0` empty, `-` missing, per quadrant NE NW SW SE); with
  `output.quadrant_columns` both follow the RPB columns of the database (168
  characters per record). `metrics.dispersion_denominator: r_out` (one search
  radius for every cloud, as in Zick and Matyas 2016) and
  `metrics.solidity_denominator: convex_hull` (total cloud area over the convex
  hull of all the clouds of the fix, in a Lambert azimuthal equal-area
  projection centred on the storm; Zhou and Matyas 2021, the reference of the
  2024 article) are implemented. `compare_configs.py` also reports
  `n_quadrants`.
- V5 measured and adopted: the radii do not change; D rises from 0.39 to 0.48
  on average (2 of 60 fixes above 1, not clipped) and S from 0.27 to 0.41. In
  the regression sample every quadrant has cloud, so the r_out fill is only
  covered by unit tests until the larger sample. A missing A, D or S is written
  as -9999 so that it fits its 6-character column.
- `rocloud.wind_profile` and option `outer_radius.source` (V6): `track` (2.3,
  r_out read from the track file) or `w06` (R_W06, radius where the Willoughby
  et al. 2006 profile with the configuration of Pérez-Alarcón et al. 2021 falls
  to 2 m s-1, computed from the maximum wind and latitude of each fix; the value
  of the file is kept in `r_out_track_km`). The profile code is that of
  `itchi-core` (`wind_profiles.py`, commit daabed2), so ROCLOUD and ITCHI share
  R_W06. It reproduces the PA21 cases of ITCHI and the r_out of the regression
  inputs within 3.5 km (Alex 2010, PA21 file; John 2024, 2025 extension).
  `compare_configs.py` also reports `r_out_km`.
- IBTrACS input (V6b): `rocloud.tracks.read_ibtracs` reads IBTrACS v04 netCDF
  basin files (`IBTrACS.NA.v04r01.nc`, `IBTrACS.EP.v04r01.nc`): the USA (NHC,
  HURDAT2) records at 00, 06, 12 and 18 UTC plus the special records at other
  hours (landfall, intensity peak), as in the 2.3 database, without the
  3-hourly interpolated times; ATCF identifiers and names, wind in
  m/s, mean R34 in km, no outer radius. `read_tracks` and `rocloud run
  --tracks` accept `.nc` files; with IBTrACS the run requires
  `outer_radius.source: w06`. Files go to `paths.ibtracs` (`data/raw/tracks`,
  not versioned). Adapted from `itchi-core` (`ibtracs.py`), reduced to the
  fields ROCLOUD uses.
- V6 measured and adopted: R_W06 differs from the r_out of the track files by
  −0.5 km on average (at most 3.2 km); no radius changes. The benefit is a
  single definition of r_out for every year and any track source.
- V7 (whole track): option `ir.domain: window` reads, for each fix, a window of
  r_out + `ir.window.margin_deg` (10°) around it instead of the fixed crop
  0-40N, 130-10W; with `ir.window.cache: masks` only the bit-packed cloud mask
  of each window is stored (`paths.mask_cache`, tens of kB per fix) so that
  re-runs need no download. `quadrants.method: azimuth` assigns vertices by
  geodesic azimuth from the centre, without the 2.3 boxes; `itcz.lon_range`
  covers both basins (180-0W). `tracks.selection: box` applies the criterion of
  the 2.3 database (at least 3 fixes in 130-60W, 10-35N) and ends each track
  before its first fix north of 35N. Fixes without r_out or north of the cut
  do not read images. Every cloud carries `touches_edge` and every fix
  `n_edge_clouds` (clouds cut by the edge of the image: radius possibly
  underestimated). `rocloud run --years`, `io.read_database` and
  `scripts/compare_with_v23.py` (v3 against the published 2.3 database, storm
  by storm). `explain_fix_change.py` and `plot_fix.py` use the r_out of the
  configuration.
- V7 checked on Alex 2010 and Patricia 2015 against the published database:
  Alex Rp +14.9 km (as the V1-V6 balance), Patricia Rp +131 km, mostly SW (ITCZ
  cut at 10N instead of 15N). `rocloud run` writes `rocloud_fixes.csv` (every
  column of every fix) next to the database; `scripts/qc_run.py` summarises a
  run (failures, W quadrants, clouds at the window edge, ranges);
  `compare_configs.py --storms` selects storms of a track file.
- RPB in version 3 (V8): `rocloud.imerg` reads GPM IMERG Final V07 half-hourly
  rates over OPeNDAP (DAP4, group `Grid`) in the window of each fix and stores
  only the rain mask (`paths.rain_cache`); `rocloud.rpb` ports `RORB.py` of 2.3
  (rain >= 2.5 mm/h touching the area of the ROCLOUD radii, contours of more
  than 20 points, ITCZ castle sized by the ROCLOUD mean radius) with the
  options of version 3 (ITCZ band and pixel cut, geodesic arcs and distances,
  azimuth quadrants). `rpb.time_window`: `half_hour_after` (2.3: the half hour
  that starts at the fix), `hour_centered` (fix +- 30 min, version 3) or
  `three_hour_centered` (fix +- 90 min); the rates of the half hours are
  averaged (each IMERG granule is already a mean rate over its half hour).
  IMERG V07 starts on 2000-06-01: earlier fixes have no RPB. `rocloud run`
  fills the five RPB columns of the database (`rpb_error` per fix in
  `rocloud_fixes.csv`); `rocloud fetch-rain` stores the rain masks
  independently of the IR, so both downloads can run at the same time.
  Experiments `rpb_half_hour` and `rpb_three_hours` for the sensitivity.
- OPeNDAP reads (IR windows and IMERG) are retried 5 times with growing waits,
  also when the dataset arrives without decoded coordinates (the server failed
  with HTTP 401 while reading the DMR++ under load).
- `rocloud.dap`: IR windows and IMERG half hours are read with one HTTP request
  each (`<granule>.dap.nc4?dap4.ce=<subset>`, persistent Earthdata session)
  instead of opening the granule with netCDF-C (`ir.access` / `rpb.access`:
  `dap4_subset`, or `opendap` for the previous reader). Measured on one IMERG
  window: 0.7 s against 5.8 s.
- `rpb.min_inside_fraction` (with `min_inside_area_km2`, `keep_center_rain`):
  optional inside rule of V3b for the rain regions of the RPB, with the
  ROCLOUD area as search area (0 = as 2.3: a region that touches counts whole).
  Applied from the stored rain masks, no download needed.
- `docs/database_README_v3.txt`: description of the version 3 database
  (168-character records, columns by position, method, changes from 2.3,
  references), draft for the Mendeley release.
- Watchdog of the process pools (`rocloud.pool`, `run.stall_timeout_s`, 600 s):
  if no fix finishes for that long (a request to Earthdata left open, seen twice
  on 2026-12-14), the pool is stopped, its fixes are recorded as stalled and the
  run goes on; running the same command again retries them. Used by `run` (IR
  and RPB) and `fetch-rain`.
- RPB only where IMERG V07 Final exists: `rpb.last_date` (2025-09-30, end of
  V07 Final production); October-November 2025 fixes have no RPB instead of an
  HTTP 404 error.
- A storm in more than one track file (IBTrACS NA and EP hold the whole track
  of storms that cross between basins: 6 storms in 1998-2025, e.g. Otto 2016)
  is processed once, from the first file (`cli.drop_seen`); it was duplicated.
- Documentation of version 3: README (inputs, production commands, masks),
  `docs/architecture.md` (production chain and new modules), roadmap status,
  `impacts.md` (V8 RPB, V9 production), `docs/v3/release.md` (checklist, texts
  for GitHub, Zenodo and Mendeley), data references in `CITATION.cff`.

Planned:

- **3.0.0**: method changes (geodesic distances, quadrants by azimuth over the whole
  track, valid-quadrant metrics, ITCZ band 0-10°N, outer radius from the ITCHI W06
  profile, RPB with IMERG V07, valid polygons without `buffer(0)`) and production
  for 1998 onwards with a single configuration.

## [2.3.1] - 2026-12-07

ROCLOUD 2.3 rewritten as the installable package `rocloud` with current
libraries (pandas 3, numpy 2, shapely 2 / GEOS 3.14, OpenCV 5, xarray). **No
numerical change**: with `configs/experiments/legacy_v23.yaml` the 60
regression fixes (Alex 2010, John 2024) are identical to the published values
(radii, Rp, A, D, S and missing values). How every part works and what it
replaced is explained in `docs/architecture.md`.

### Added

- `configs/default.yaml` and `configs/experiments/legacy_v23.yaml`: every option of
  the algorithm in YAML; the legacy experiment reproduces 2.3, known issues
  included. `rocloud.config` merges, validates and fingerprints them.
- `rocloud.tracks` and `rocloud.units`: PA21 per-storm and basin files as a
  standard track table (replaces `data_lec` and `cambiar_sufijos`).
- `rocloud.mergir`: IR images with xarray, local cache and direct OPeNDAP crop
  from Earthdata Cloud, parallel prefetch (replaces `lec_imag`).
- `rocloud.segmentation` and `rocloud.itcz`: cloud mask, OpenCV contours,
  polygons, search circle, ITCZ cut and area filter (replace `correc`, `bina`,
  `contornos`, `convcoor`, `filtcloud`, `circulo`, `rectificacion`, `areapoly`
  and the polygon part of `cal_pol`). The ITCZ cut repairs invalid polygons with
  `buffer(0)` first, as `geopandas.overlay(make_valid=True)` did implicitly in 2.3.
- `rocloud.radii`, `rocloud.metrics`, `rocloud.pipeline`: quadrant radii, Rp, A,
  D and S with the 2.3 definitions (replace `calculo_radios`, `multipoint`,
  `inters`, `dist`, `radio_prom`, `assym`, `disp`, `cuad`, `soli`, `ctfield`,
  `polyarc`); fixes processed in parallel, failures recorded per fix.
- `rocloud.io`: output format `database` (default), the layout of the published
  database (one file per basin, HURDAT2-style storm headers, 19 fixed-width
  columns, RPB as -9999 until it exists), with records in time order, header =
  records written and CRLF; options `output.mws` (`kt` in v3, `kmh_truncated` as
  published) and `output.keep_missing_fixes`. Per-storm 2.3 formats (`.dat`,
  `.csv`) for the regression and NetCDF with provenance (version, git commit,
  configuration and its SHA-256). Replaces `save_df`, `trim_all_columns`,
  `data_text`.
- Command line `rocloud fetch-ir` and `rocloud run` (configuration file, basin or
  single-storm tracks, `--select`, parallel processes, log, per-fix error table)
  instead of `input()`, absolute paths and silent `try/except`.
- Regression infrastructure: IR cache of the 60 fixes
  (`scripts/build_regression_ir.py`, `tests/data/regression/ir_manifest.csv`),
  environment of the original libraries (`environment-legacy.yml`) and runner of
  the unmodified 2.3 (`scripts/run_legacy_v23.py`), polygons of 2.3 as reference
  (`scripts/dump_legacy_polygons.py`), published Alex 2010 block of the database,
  diagnostic scripts (`inspect_mergir_grid.py`, `compare_ir_crop.py`,
  `compare_polygons.py`).
- `docs/architecture.md`; exact environments in `environment.lock.yml` and
  `environment-legacy.lock.yml`.

### Verified

- The IR crops downloaded for 2.3 in 2021 and the same window of Earthdata
  Cloud OPeNDAP are identical (32 of 32 images of Alex 2010).
- The unmodified 2.3 in `rocloud-legacy` reproduces 60 of 60 regression fixes.
- `rocloud` reproduces 60 of 60 fixes; 720 of 722 cloud polygons are identical,
  2 (Alex 2010, fix 28) differ only by zero-area spikes kept by GEOS 3.11 and
  dropped by GEOS 3.14, with no effect on any radius or metric.
- `rocloud run` reproduces the per-storm 2.3 files byte for byte and the
  published database block of Alex 2010 character by character (records sorted).

### Documented

- `docs/historial/README.md`: known issues of 2.3, the 30°N cut-off and silent
  failures of the 2025 extension, the IR crop (0-40°N, 1101 × 3300 pixels), and
  the defects of the published database files (hours out of order, header
  counts, `\r\r\n`, fixed width instead of tabs, `MWS` in km/h although labelled
  knots).

### Changed

- `pyproject.toml` uses an SPDX license string (setuptools ≥ 77).

## [2.3.0] - 2026-12-07

Snapshot of the code and outputs behind Perez-Estrada and Dominguez (2024),
Data in Brief 57, 111179.

### Added

- `legacy/`: ROCLOUD 2.3 (`ROCLoud_V2.3.py`, March 2022), its 2025 extension
  (`rocloud_extension_2025.ipynb` and `.py`), `Separar_textos.py` and `RORB.py`,
  byte for byte as in the original folders (SHA-256 in `legacy/SHA256SUMS`).
- `tests/data/regression/`: input and output of Alex 2010 (AL012010) and
  John 2024 (EP112024), with integrity tests.
- Repository skeleton: README, MIT license, citation file, environment and
  local tests (`python -m pytest`; no CI).

### Known issues (inherited from 2.3, not fixed in this release)

See `docs/historial/README.md`. In short: the 2000-2020 and 2021-2024 parts of
the database use different outer-radius sources and different latitude cut-offs
(35°N vs 30°N); distances are degrees × 111.1 km; asymmetry is 1.0 whenever a
quadrant is empty; the IR grid origin is hard-coded; the `MWS` column is in km/h,
not knots.
