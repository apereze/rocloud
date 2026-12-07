# Regression references (ROCLOUD 2.3)

Frozen pairs of input and output used to check that the refactored package
reproduces ROCLOUD 2.3. SHA-256 sums in `SHA256SUMS`; the files keep their
original CRLF line endings.

| File | Origin | Rows | Format |
|---|---|---|---|
| `alex2010_input.dat` | rows of block `AL012010` in `MAESTRIAtres/NATL_TCSize_2000-2020.dat` (Pérez-Alarcón et al., 2021); byte for byte identical to `S7/NA/AL012010.dat`, the file read by ROCLOUD 2.3 | 32 | comma separated, 12 columns: `date time lat lon MWS CPSL ERMWS R34 R50 R64 R100 TCOR`; `MWS` in km/h, `TCOR` (outer radius) in km |
| `alex2010_v23.dat` | `MAESTRIAtres/800/NA/AL012010.dat`, written by `ROCLoud_V2.3.py` | 32 | tab separated, 14 columns: `date time lat lon MWS CPSL rne rnw rsw rse Rp A D S` |
| `john2024_input.dat` | `1_ROCLOUD_Extensión/EP_PA/EP112024.dat`; outer radius from the local W06 in `2_wind_profile_radii.ipynb` | 28 | as the Alex input; `MWS` in m/s, R34-R100 empty |
| `john2024_v23.dat` | `1_ROCLOUD_Extensión/EP_PA_ROC/EP112024.dat`, written by `rocloud.ipynb` | 28 | comma separated, 16 columns: `dd mm yy hh lat lon R34 R rne rnw rsw rse Rp A D S` |

| `alex2010_pa21_block.dat` | block `AL012010` of `MAESTRIAtres/NATL_TCSize_2000-2020.dat`, header included | 32 + header | PA21 basin format: `AL012010, ALEX, 32,` then the rows of `alex2010_input.dat` |
| `alex2010_database.dat` | block `AL012010` of `NA_TCSize_2000_2020.dat` as published on Mendeley Data (doi:10.17632/5bpzbwhynd.1) | 32 + header | published database layout, bytes untouched (records end in `\r\r\n`, hours out of order) |

Missing values are `-9999`. Radii in km; A, D, S dimensionless.

Caveats:

- `john2024_v23.dat` was produced by the notebook, which skips fixes north of
  30°N. John 2024 never reaches 30°N, so the reference is not affected.

## Infrared images

ROCLOUD 2.3 read `D:/IR/merg_YYYYMMDDHH_4km-pixel.nc4.nc4` (backup now in
`E:/RESPALDO_MAESTRIA/IR`, not versioned). The `history` attribute of
`merg_2010062418` shows they are OPeNDAP subsets downloaded on 2021-10-10 from
`disc2.gesdisc.eosdis.nasa.gov` (Hyrax 1.16.3) with the constraint

    Tb[0:1][1648:2748][1374:4673],time,lat[1648:2748],lon[1374:4673]

that is, both half hours, 1101 × 3300 pixels of the native 3298 × 9896 grid,
centres from 0.018°S to 40.006°N and from 129.998°W to 9.986°W. `Tb` is float32
in K with `_FillValue = -9999`.

`scripts/compare_ir_crop.py` compared that file with the same window served
today by Earthdata Cloud OPeNDAP: coordinates equal, same mask (15 439 and
15 625 missing pixels) and 0 differences in 3.6 × 10⁶ pixels for both half
hours. The cloud server returns `Tb` as int16 with the same fill value, so
rebuilt files must be written as float32 with `_FillValue = -9999` to keep the
arithmetic of the legacy reader.

## Result of regression step 3 (2026-12-07)

`scripts/run_legacy_v23.py` ran the unmodified `legacy/ROCLoud_V2.3.py` in the
`rocloud-legacy` environment (`environment-legacy.yml`: Python 3.9.15, numpy
1.22.4, pandas 1.4.4, geopandas 0.10.2, shapely 1.8.5 with GEOS 3.11.0, pyproj
3.3.1, OpenCV 4.5.5) on the images of `data/interim/ir_regression`:

| Case | Images | Fixes identical to the reference |
|---|---|---|
| Alex 2010 | 32 originals from the D:/IR backup, all identical to Earthdata Cloud | 32 / 32 |
| John 2024 | 28 rebuilt from Earthdata Cloud with the legacy crop and encoding | 28 / 28 |

Radii, Rp, A, D, S and the missing pattern match exactly (|Δ| = 0). This also
confirms that the 2025 extension used the same IR crop.

To repeat it:

```bash
conda activate rocloud
python scripts/build_regression_ir.py --legacy-dir /path/to/D_IR_backup --parity
conda activate rocloud-legacy
python scripts/run_legacy_v23.py
```

`ir_manifest.csv` lists source, shape, missing pixels and SHA-256 of every
image used. The SHA-256 of rebuilt images identifies the files of this run but
is not reproducible (the `history` attribute carries the build time); a rebuild
is verified by its `Tb` values, not by its bytes.

What each case exercises: Alex 2010 covers the ITCZ branch with the TC north of
15°N, landfall and non-synoptic fixes (1500 and 0200 UTC); John 2024 has 11 fixes
south of 15°N (ITCZ cut active) and was run with pandas ≥ 2.
