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

## Modules still to write

`mergir` (images with xarray, cache and OPeNDAP), `segmentation` and `itcz`
(clouds and ITCZ cut), `radii` and `metrics`, `io` and `pipeline` (formats,
command line, parallel execution).
