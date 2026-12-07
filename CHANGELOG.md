# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/).

## [Unreleased]

### Added

- `scripts/inspect_mergir_grid.py`: grid of GPM_MERGIR.1 on Earthdata Cloud OPeNDAP
  and error of the legacy fixed grid.
- `scripts/compare_ir_crop.py`: value-by-value parity between a legacy IR crop
  and Earthdata Cloud OPeNDAP (0 differences for 2010-06-24 18 UTC).
- `scripts/build_regression_ir.py` and `tests/data/regression/ir_manifest.csv`:
  IR cache of the 60 regression fixes (32 original images with exact parity,
  28 rebuilt from Earthdata Cloud).
- `environment-legacy.yml` and `scripts/run_legacy_v23.py`: runs the unmodified
  ROCLOUD 2.3 and compares with the references. **Regression step 3 passed:
  60 of 60 fixes identical.**

### Changed

- Regression and history notes: the Alex 2010 input is the original file, and
  the legacy IR crop is 1101 × 3300 pixels, 0-40°N (not 0-60°N).

### Refactor 2.3.1 (in progress)

- `configs/default.yaml` and `configs/experiments/legacy_v23.yaml`: every option of
  the algorithm in YAML; the legacy experiment reproduces 2.3, known issues
  included. `rocloud.config` merges, validates and fingerprints them.
- `rocloud.tracks.read_pa21` and `rocloud.units`: per-storm PA21 input as a
  standard track table (replaces `data_lec` and `cambiar_sufijos`).
- `rocloud.mergir`: IR images with xarray, local cache and direct OPeNDAP crop,
  parallel prefetch (replaces `lec_imag`).
- `rocloud.segmentation` and `rocloud.itcz`: cloud mask, OpenCV contours,
  polygons, search circle, ITCZ cut and area filter (replace `correc`, `bina`,
  `contornos`, `convcoor`, `filtcloud`, `circulo`, `rectificacion`, `areapoly`
  and the polygon part of `cal_pol`); `scripts/dump_legacy_polygons.py` saves
  the polygons of 2.3 as reference. Option `segmentation.tb_threshold_c`
  replaces `tb_threshold_k`. The ITCZ cut repairs invalid cloud polygons with
  `buffer(0)` first, as `geopandas.overlay(make_valid=True)` did implicitly in 2.3.
- Polygon regression: 720 of 722 polygons identical to 2.3; 2 (Alex 2010, fix 28)
  differ only by zero-area spikes kept by GEOS 3.11 and dropped by GEOS 3.14 when
  repairing invalid contours, with identical quadrant radii.
  `scripts/compare_polygons.py` diagnoses one fix.
- `rocloud.radii`, `rocloud.metrics` and `rocloud.pipeline.run_storm`: quadrant
  radii, Rp, A, D and S with the 2.3 definitions (replace `calculo_radios`,
  `multipoint`, `inters`, `dist`, `radio_prom`, `assym`, `disp`, `cuad`, `soli`,
  `ctfield`, `polyarc`); `tests/test_metrics.py` compares every number of the
  60 regression fixes with the published database: **identical in 60 of 60
  fixes** (radii, Rp, A, D, S and missing values).
- `rocloud.io`: writers of the 2000-2020 `.dat` and 2021-2024 `.csv` formats,
  byte for byte identical to the published files, and NetCDF with units and
  provenance (version, git commit, configuration and its SHA-256); replaces
  `save_df`, `trim_all_columns`, `data_text`.
- Output format `database` (default): the layout of the published database
  (one file per basin, HURDAT2-style storm headers, 19 fixed-width columns, RPB
  as -9999 until it exists), checked character by character against the
  published block of Alex 2010; records in time order, header = records written,
  CRLF. Options `output.mws` (`kt` in v3, `kmh_truncated` as published) and
  `output.keep_missing_fixes`. Readers for PA21 basin files with storm headers
  (`read_pa21_blocks`, `read_tracks`); `storm_name` in the track table;
  `--select` in the command line.
- `rocloud` command line (`rocloud fetch-ir`, `rocloud run`): configuration
  file, several storms per call, parallel processes, log file and per-fix error
  table instead of `input()`, absolute paths and silent `try/except`.
  `rocloud.pipeline` processes fixes in parallel and records failures per fix.
- `scripts/run_legacy_v23.py` silences the three known geopandas 0.10 warnings;
  `pyproject.toml` uses an SPDX license string (setuptools ≥ 77).
- `docs/architecture.md`: what each module does and what replaced which part of 2.3.

Planned:

- **2.3.1**: refactor of ROCLOUD 2.3 into `src/rocloud` with no numerical change,
  validated against the frozen references in `tests/data/regression/`.
- **3.0.0**: method changes (geodesic distances, quadrants by azimuth over the whole
  track, valid-quadrant metrics, ITCZ band 0-10°N, outer radius from the ITCHI W06
  profile) and production for 1998 onwards with a single configuration.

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

The published database files have their own defects (hours out of order,
header counts, line ends, `MWS` labelled as knots but in km/h); see
`docs/historial/README.md`.


See `docs/historial/README.md`. In short: the 2000-2020 and 2021-2024 parts of
the database use different outer-radius sources and different latitude cut-offs
(35°N vs 30°N); distances are degrees × 111.1 km; asymmetry is 1.0 whenever a
quadrant is empty; the IR grid origin is hard-coded; the `MWS` column is in km/h,
not knots.
