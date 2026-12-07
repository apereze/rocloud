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
python -m pytest                     # unit tests and regression
```

The command-line interface (`rocloud fetch-ir`, `rocloud run`) arrives with the
pipeline module.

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
| `ir.crop` | MERGIR window, native indices | rows 1648-2748, columns 1374-4673 (0-40°N, 130-10°W) | same until the domain is extended |
| `ir.grid` | pixel to longitude/latitude | fixed origin and spacing of `convcoor` | coordinates of the file |
| `segmentation` | cloud threshold, contour length, minimum area | Tb ≤ 233.15 K, > 10 points, ≥ 800 km² | same; coldest-pixel quirk fixed |
| `search.circle` | search circle of radius r_out | circle in degrees (r_out / 111.1) | geodesic circle |
| `itcz.lat_max_deg` | northern edge of the ITCZ band | 15°N | 10°N |
| `quadrants` | quadrant boxes and latitude cut-off | 130-10°W, 0-40°N, fixes ≤ 35°N | same until the domain is extended |
| `distance` | distances | degrees × 111.1 km (× 111.11 in D) | geodesic |
| `metrics` | A, D, S definitions | A with empty quadrants, D over quadrant radius, S over 4-arc polygon | valid quadrants, r_out, convex hull |
| `output.format` | written product | 14-column `.dat` | NetCDF with metadata |

## Tracks (`rocloud.tracks`, `rocloud.units`)

Every track source becomes one **standard track table**, one row per fix:
`storm_id, time, lat, lon, vmax_ms, pmin_hpa, r34_km, r_out_km`, with NaN for
missing values (-9999 and 9999 in the inputs).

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

## Modules still to write

`segmentation` and `itcz`
(clouds and ITCZ cut), `radii` and `metrics`, `io` and `pipeline` (formats,
command line, parallel execution).
