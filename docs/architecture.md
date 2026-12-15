# Architecture of the `rocloud` package

This document explains each module, what it replaced in ROCLOUD 2.3 and how it
is configured. It grows with the 2.3.1 refactor; modules not yet written are
listed at the end.

Rule of the 2.3.1 refactor: modern libraries and structure, **same numbers**.
Every peculiarity of the 2.3 method is an explicit option of
`configs/experiments/legacy_v23.yaml`; version 3 changes those options and
reports the effect of each one.

## Running

```bash
conda activate rocloud
rocloud run --config configs/experiments/legacy_v23.yaml \
    --tracks tests/data/regression/alex2010_pa21_block.dat --out outputs/database
python -m pytest                     # unit tests and regression
```

The chain behind `rocloud run`, module by module:

```
tracks file ──read_pa21──► track table ──┐
                                         ▼  for each fix (in parallel)
                 ir_image (cache / OPeNDAP) ──► cloud_polygons (mask, contours,
                 circle, ITCZ, area) ──► quadrant_radii
                                         ▼  per storm
                 mean_radius, asymmetry, dispersion, solidity ──► io.write
```

## Configuration (`rocloud.config`)

`configs/default.yaml` declares every option with the values targeted by
version 3. An experiment file overrides only the keys it lists:

```python
from rocloud.config import load_config, config_hash
cfg = load_config("configs/experiments/legacy_v23.yaml")
cfg["itcz"]["lat_max_deg"]   # 15.0 (default 10.0)
config_hash(cfg)              # SHA-256 written in the metadata of every product
```

`load_config` merges the two files, checks categorical options against
`CHOICES` and the options that depend on others against `REQUIRES`, and raises
`ConfigError` on anything unknown or missing. Options marked `(v3)` in
`default.yaml` are declared but implemented only in 3.0.0.

| Section | What it controls | 2.3 (legacy_v23) | Version 3 (default) |
|---|---|---|---|
| `tracks.mws_unit` | unit of the wind column of the input | km/h | kt |
| `ir.time_rule` | which image is used for a fix | HH:00 of the hourly file | nearest half hour |
| `ir.domain`, `ir.crop`, `ir.window` | where the image comes from | fixed crop, rows 1648-2748, columns 1374-4673 (0-40°N, 130-10°W) | window of r_out + 10° around each fix; only its cloud mask is stored |
| `ir.grid` | pixel to longitude/latitude | fixed origin and spacing of `convcoor` | coordinates of the file |
| `segmentation` | cloud threshold, contour length, minimum area | Tb − 273.15 ≤ −40 °C, > 10 points, ≥ 800 km² | same; coldest-pixel quirk fixed |
| `search.circle` | search circle of radius r_out | circle in degrees (r_out / 111.1) | geodesic circle |
| `itcz.lat_max_deg` | northern edge of the ITCZ band | 15°N | 10°N |
| `quadrants` | quadrant assignment and latitude cut-off | boxes 130-10°W, 0-40°N, fixes ≤ 35°N | geodesic azimuth from the centre, fixes ≤ 35°N |
| `tracks.selection` | storms and fixes processed | the input lists | ≥ 3 fixes in 130-60°W, 10-35°N; track cut before its first fix north of 35°N |
| `outer_radius` | r_out | column of the track file | W06 profile (PA21 configuration), as R_W06 in ITCHI |
| `rpb` | radius of the precipitation band | not computed by the package | IMERG V07, fix ± 30 min, ≥ 2.5 mm/h |
| `distance` | distances | degrees × 111.1 km (× 111.11 in D) | geodesic |
| `metrics` | A, D, S definitions | A with empty quadrants, D over quadrant radius, S over 4-arc polygon | valid quadrants, r_out, convex hull |
| `output` | written product | `database` layout, MWS in truncated km/h, fixes without radii dropped | `database` layout, MWS in knots, every fix kept |

## Tracks (`rocloud.tracks`, `rocloud.units`)

Every track source becomes one **standard track table**, one row per fix:
`storm_id, storm_name, time, lat, lon, vmax_ms, pmin_hpa, r34_km, r_out_km`,
with NaN for missing values (-9999 and 9999 in the inputs). `read_tracks`
detects whether a file is a PA21 basin file (storm headers, read by
`read_pa21_blocks`) or a single storm (`read_pa21`).

```python
from rocloud.tracks import read_pa21
tr = read_pa21("tests/data/regression/alex2010_input.dat",
               storm_id="AL012010", mws_unit="kmh")
```

Replaced from 2.3:

- `data_lec` split the date into day, month, year and hour columns and kept only
  the integer hour; `read_pa21` keeps the full timestamp (`time`), and the
  choice of image is made later by `ir.time_rule`.
- `cambiar_sufijos` converted `"93.0W"` to `-93.0` row by row, modifying the
  array returned by `to_numpy()` in place (read-only under pandas 3);
  `parse_coordinate` does it in one vectorised step and also handles S.
- Wind is stored in m/s. The unit of the input must be given because the PA21
  files use km/h and the 2021-2024 files m/s (`rocloud.units.to_ms`).

The tests check that positions, times and outer radius equal what ROCLOUD 2.3
wrote for Alex 2010 and John 2024. Readers for IBTrACS and HURDAT2 come with
version 3.

## Infrared images (`rocloud.mergir`)

`ir_image(fix_time, cfg)` returns the brightness temperature of the image used
for a fix as an `xarray.DataArray` (K, float32, NaN where missing) with its real
`lat` and `lon` coordinates:

```python
from rocloud.mergir import ir_image, prefetch
tb = ir_image(tr["time"].iloc[0], cfg)          # one fix
prefetch(tr["time"], cfg, workers=4)            # fill the cache for a storm
```

Three decisions, in order:

1. **Which image.** `ir.time_rule`: `floor_hour` takes HH:00 of the hourly file,
   as 2.3 did (a 0230 fix uses 0200); `nearest_half_hour` takes the closest of
   the two half-hourly images (version 3).
2. **Where from.** `ir.sources`, tried in order. `cache` looks for
   `merg_YYYYMMDDHH_4km-pixel.nc4` (or the `.nc4.nc4` name of the files
   downloaded for 2.3) in `paths.ir_cache`. `opendap` opens the granule on
   Earthdata Cloud lazily with xarray and transfers only the window
   `ir.crop` (about 15 MB for both half hours instead of the global file).
   Credentials: `~/.netrc` and `~/.dodsrc` (see the README).
3. **How it is stored.** Every download is written to the cache with the
   encoding of the 2.3 files (float32 K, `_FillValue = -9999`, deflate), via a
   temporary `.part` file so an interrupted run never leaves a broken image.

`prefetch` fills the cache for many fixes with a pool of **processes** (the
netCDF-C and HDF5 libraries are not thread safe) and reports failures per
granule instead of stopping the run.

Replaced from 2.3:

- `lec_imag` built the path `D:/IR/merg_..._4km-pixel.nc4.nc4`, opened it with
  `netCDF4.Dataset` without closing it, always used the first half hour and
  returned a bare array in °C. Now the path comes from the configuration, the
  file is closed, the half hour follows `ir.time_rule`, the coordinates travel
  with the data and the conversion to °C is part of the segmentation.
- Images no longer need to be downloaded by hand beforehand: a missing image is
  fetched on demand.

The tests check the cache round trip with a synthetic granule, and that the image
of Alex at 2010-06-24 18 UTC read from the regression cache is identical, pixel
by pixel, to what the 2.3 reader obtained (1101 × 3300 pixels, 15 439 missing,
190-329 K).

## Cloud polygons (`rocloud.segmentation`, `rocloud.itcz`)

`cloud_polygons(tb, lon, lat, r_out_km, cfg)` returns the cloud polygons of one
fix with their geodesic area, as a GeoDataFrame (`geometry`, `area_km2`):

```python
from rocloud.segmentation import cloud_polygons
fix = tr.iloc[0]
tb = ir_image(fix["time"], cfg)
clouds = cloud_polygons(tb, fix["lon"], fix["lat"], fix["r_out_km"], cfg)
```

Steps, in the order of 2.3, with the function that replaces each old one:

| Step | 2.3 | Now | Notes |
|---|---|---|---|
| 1. Cloud mask | `correc`, `bina` | `cloud_mask` | cloud if Tb − 273.15 ≤ −40 °C (float32 as in 2.3, i.e. Tb ≤ 233 K); missing pixels are background. 2.3 marked missing pixels by replacing the minimum of the image, which removes the coldest valid pixels when nothing is missing (issue 9); kept with `drop_coldest_when_complete: true` in `legacy_v23` |
| 2. Contours | `contornos` | `find_contours` | `cv2.findContours`, external contours, simple chain; at least 11 points ("more than 10"). Kept on purpose: another tracer would move the vertices |
| 3. Pixel to lon/lat | `convcoor` | `pixel_to_lonlat` | `legacy_fixed`: origin 130°W, 0°N, Δ = 0.036392212° / 0.036388397°, rounded to 0.01°; `file`: coordinates of the image (v3) |
| 4. Search circle | `circulo`, `filtcloud` | `search_circle` | circle of 629 vertices and radius r_out/111.1 degrees; polygons that do not intersect it are dropped |
| 5. ITCZ cut | `rectificacion` | `itcz.cut` | see below |
| 6. Split and filter | `gdf_explode`, `intersects` | `shapely.get_parts` | parts that no longer intersect the circle are dropped |
| 7. Area | `areapoly`, `cal_pol` | `geodesic_area_km2` | `pyproj.Geod(ellps="WGS84")`; polygons ≥ 800 km² |
| 8. Inside fraction (v3) | — | `inside_fraction` | share of the geodesic area of each cloud inside the search circle, stored as `inside_fraction`; with `search.min_inside_fraction` > 0 clouds below it are left out. 2.3 counts a cloud whole as soon as it touches the circle (0); a cloud that is kept still counts whole, so radii can exceed r_out |

**ITCZ cut.** Clouds between the equator and `itcz.lat_max_deg` (15°N in 2.3,
10°N in v3) are taken as ITCZ convection, except in a square notch of half side
r below the storm. If the circle touches the band, every cloud that intersects
the "castle" (band minus notch) is replaced by its difference with it. If the
storm is north of the band and the circle does not touch it, 2.3 uses the band
raised to 15.1°N plus a column up to lat − r below the storm; this is kept as
it was. Differences that become geometry collections keep only their polygonal
parts, as `geopandas.overlay(how="difference")` did.

One step of 2.3 was hidden inside `geopandas.overlay`: its default
`make_valid=True` repairs every invalid polygon of the fix with `buffer(0)`
before the difference, including those that do not touch the mask. Contours
traced by OpenCV and rounded to 0.01° often touch or cross themselves, and GEOS
refuses to subtract from an invalid polygon ("TopologyException: side location
conflict"). `itcz.cut` applies the same repair explicitly, only when the ITCZ
mask is used, exactly as 2.3 did.

**Known library difference.** `buffer(0)` of a contour with one-pixel
protrusions (traced by OpenCV as out-and-back "spikes" of zero area) keeps or
drops the spike vertex depending on the GEOS version: GEOS 3.11 (2.3
environment) kept some that GEOS 3.14 drops. The area changes by about
10⁻⁵ km² and the vertex moves up to one pixel diagonal (0.057°). In the
regression cases it affects 2 of 722 polygons (Alex 2010, fix 28) and none of
the quadrant radii. The polygon test reports these cases as "repair" (symmetric
difference < 0.01 km², relative area < 10⁻⁵) and fails on any other
difference; the decisive criterion is the comparison of radii and metrics.
Version 3 should build valid polygons from the start instead of repairing them.

`scripts/compare_polygons.py <case> <fix>` shows, polygon by polygon, what
differs in one fix and the quadrant radii obtained from each set.

What disappears: building GeoDataFrames fix by fix with `pd.concat`, the
`geopandas.overlay` machinery for a single mask polygon, and the deprecated
`GeoDataFrame.explode` default.

`cloud_polygons(..., return_stages=True)` also returns the intermediate
polygons (contours, clouds touching the circle, after the ITCZ cut, areas and
inside fractions, the circle and the ITCZ mask). `scripts/explain_fix_change.py`
and `scripts/plot_fix.py` use them, so the diagnostics follow exactly the same
procedure as the computation.

Tests: the threshold in float32, the coldest-pixel quirk, the fixed grid of
`convcoor`, a synthetic cloud disk and the castle vertices; and the regression,
which compares every polygon of the 60 fixes with the polygons saved from 2.3 by
`scripts/dump_legacy_polygons.py` (same number per fix, same areas to 10⁻⁶ km²
and same geometry up to vertex order).

## Radii and metrics (`rocloud.radii`, `rocloud.metrics`, `rocloud.pipeline`)

`run_storm(tracks, cfg)` runs the whole method for one storm and returns two
tables: the per-fix results (track columns plus `r_ne, r_nw, r_sw, r_se,
r_mean, asymmetry, dispersion, solidity, n_clouds`) and the cloud polygons
(`fix, area_km2, geometry`).

```python
from rocloud.pipeline import run_storm
result, clouds = run_storm(tr, cfg)
```

**Quadrant radii** (`radii.quadrant_radii`, replaces `calculo_radios`,
`multipoint`, `inters`, `dist`). For each quadrant, the distance from the centre
to the farthest exterior vertex of the clouds inside the quadrant box: NE is
lon ≤ x ≤ −10, lat ≤ y ≤ 40, and so on, edges included, so a vertex on the
meridian or parallel of the centre counts in two quadrants. In 2.3 this took
one MultiPoint conversion per polygon and four `geopandas.overlay` calls per
fix; now it is one selection over the array of vertices. A quadrant without
vertices has radius 0; a fix without clouds, or north of 35°N, has no radii
(NaN in the tables, −9999 in the 2.3 files). Distance in `legacy_v23`:
√(Δlon² + Δlat²) × 111.1 km, rounded to 0.01 km.

**Metrics** (`metrics`, replace `radio_prom`, `assym`, `disp`, `cuad`, `soli`,
`ctfield`, `polyarc`):

| Metric | 2.3 definition (`legacy_v23`) | Version 3 option |
|---|---|---|
| Rp `r_mean` | mean of radii > 0 | same |
| A `asymmetry` | (Rmax − Rmin)/Rmax over the four radii: one empty quadrant gives 1.0 (issue 4) | `valid`: radii > 0 only, at least two |
| D `dispersion` | Σ (A_i/A)(r_centroid,i / R_q); R_q is the radius of the quadrant whose box strictly contains the planar centroid of cloud i; r_centroid uses 111.11 km per degree | `r_out` as common denominator |
| S `solidity` | cloud area / geodesic area of the polygon of four arcs with the quadrant radii | convex hull |

Two details kept for exactness: group sums (total cloud area of a fix, sum of
the D terms) use pandas, which applies the same compensated summation as in
2.3; and fixes without radii enter A, D and S with radii −9999, as in 2.3
(A = −0.0 in the files; D and S meaningless for fixes north of 35°N). Version 3
leaves them NaN.

`tests/test_metrics.py::test_storm_equals_rocloud_2_3` is the decisive test of
2.3.1: radii, Rp, A, D and S of the 60 regression fixes must equal the
published values within 0.01 (their rounding unit), with the same missing values.

## Geodesy (`rocloud.geodesy`, version 3)

With `distance.method: geodesic` and `search.circle: geodesic` every distance is
measured on the WGS84 ellipsoid with `pyproj.Geod`: the quadrant radii (centre to
farthest vertex), r_centroid in D, the search circle (629 directions, as the 2.3
circle) and the four arcs of S. 2.3 used sqrt(dlon² + dlat²) × 111.1 km, which
overstates zonal distances by 1/cos(latitude). The ITCZ notch takes the extent
of the geodesic circle (west, east and south edges) instead of a square of
r/111.1 degrees. The quadrant boxes do not change.

## Output and command line (`rocloud.io`, `rocloud.cli`)

`io.write(result, path, cfg)` writes the table of `run_storm` in
`output.format`:

| Format | File | Content |
|---|---|---|
| `database` (default) | `<basin>_TCSize_<first>_<last>.dat`, one per basin (AL → NA, EP and CP → EP) | layout of the published database: per storm, header `AL012010,               ALEX,     32,` and fixed-width records of 156 characters, `date time lat lon MWS CPSL rne rnw rsw rse Rp A D S` + 4 RPB radii and RPB mean (−9999.00 where there is no RPB), and with `output.quadrant_columns` (v3) `n_quadrants` and `radius_source`, 168 characters; time order, header = records written, CRLF. `output.mws`: `kt` (v3) or `kmh_truncated` (as published); `output.keep_missing_fixes`: `true` (v3) or `false` (as published) |
| `legacy_v23_dat` | `<storm>.dat` | the 2000-2020 database: 14 tab-separated columns `date time lat lon MWS CPSL rne rnw rsw rse Rp A D S`, radii with 2 decimals, −9999 missing, CRLF line ends |
| `extension_2025_csv` | `<storm>.csv` | the 2021-2024 files: 16 comma-separated columns `dd mm yy hh lat lon R34 R rne rnw rsw rse Rp A D S` |
| `netcdf` | `<storm>.nc` | one variable per result along `fix`, with units; global attributes with package version, git commit (`-dirty` if there are uncommitted changes), configuration name, its SHA-256 and full YAML |

The `database` writer reproduces the published block of Alex 2010 character by
character in its ROCLOUD part once the records are put in time order (the
published file has the hours of each day shuffled; see `docs/historial`). The
two per-storm formats are byte-for-byte identical to the regression files; they
are kept for the regression tests and for comparing with the 2.3 working files. 2.3 re-read the input file to copy its first six columns
(`save_df`); now they are written from the track table, `MWS` converted back to
the input unit.

`rocloud fetch-ir` fills the image cache; `rocloud run` does the rest:

- `--config` experiment YAML; `--tracks` PA21 basin files (with storm headers,
  e.g. `NATL_TCSize_2000-2020.dat`) or single-storm files (identifier = file
  name, name `UNNAMED`); `--select` file with the storm identifiers to keep;
  `--mws-unit` overrides `tracks.mws_unit`;
  `--workers` number of processes (default 4); `--out` and `--format`
  override `paths.output` and `output.format`.
- Before computing a storm, its images are prefetched, so parallel workers do
  not download the same granule (cache files are written atomically anyway).
- Fixes run in parallel processes; a fix that fails keeps its row with the
  error message and no radii; a storm that fails does not stop the others.
  The log goes to the screen and to `rocloud.log`; failed fixes to
  `<storm>_errors.csv`; the exit status is 1 if anything failed.

Replaced from 2.3: `input()` for the basin, `D:/` and `E:/` paths, the loop over
`listado*.dat`, `print(i)` per fix and the silent `try/except` of the 2025
notebook.

## Version 3: whole tracks, windows and RPB

The production chain of version 3 (`configs/default.yaml`):

```
IBTrACS (NA, EP) ──read_ibtracs──► NHC records at 00/06/12/18 UTC + special records
        ──select_storms──► >= 3 fixes in 130-60W, 10-35N; cut before the first fix north of 35N
        ──apply_outer_radius──► r_out = R_W06 (W06 profile, 2 m/s, PA21)
for each fix (processes):
        window of r_out + 10 deg ──dap──► MERGIR Tb (one DAP4 request) ──► cloud mask (stored)
        cloud_polygons (ITCZ cleared on the pixels, inside rule) ──► radii by azimuth
for each storm: Rp, A, D, S; empty quadrants take r_out (letter W)
for each fix with radii (June 2000 to September 2025):
        IMERG V07, fix +- 30 min ──dap──► rain mask (stored) ──► rpb.rpb_radii
──► basin files of the database + rocloud_fixes.csv (every column of every fix)
```

| Module | Role |
|---|---|
| `tracks.read_ibtracs`, `tracks.select_storms` | IBTrACS v04 basin files: USA (HURDAT2) records, ATCF identifiers, wind in m/s, mean R34; selection criterion of the 2.3 database |
| `wind_profile` | W06 profile, copied from `itchi-core` (`wind_profiles.py`), and `apply_outer_radius` (`outer_radius.source: w06`) |
| `mergir.ir_window`, `mergir.window_subset` | window around a fix: from a cached crop (regression), from a stored cloud mask, or from Earthdata with one DAP4 request; the mask (bit-packed, about 30 kB) is all the segmentation needs |
| `dap` | one authenticated HTTP request per subset (`.dap.nc4?dap4.ce=`), persistent Earthdata session per process |
| `radii.quadrant_masks` | `quadrants.method: azimuth`: NE [0, 90), SE [90, 180), SW [180, 270), NW [270, 360) degrees of geodesic azimuth |
| `segmentation.touches_edge` | clouds that reach the edge of the window (`n_edge_clouds`: radius possibly underestimated) |
| `imerg` | IMERG V07 half hours of a fix (`rpb.time_window`), averaged, stored as a rain mask |
| `rpb` | RPB of `RORB.py` with the options of version 3 |

Downloads and computation are separated by the stored masks: `rocloud run`
downloads what is missing and computes; a second `rocloud run` with the same
threshold reads only the masks (minutes instead of hours). `rocloud fetch-rain`
stores the IMERG masks while the IR is being read. Failed fixes keep their row
with the error and are retried by running the same command again.

