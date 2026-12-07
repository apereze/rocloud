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

What each case exercises: Alex 2010 covers the ITCZ branch with the TC north of
15°N, landfall and non-synoptic fixes (1500 and 0200 UTC); John 2024 has 11 fixes
south of 15°N (ITCZ cut active) and was run with pandas ≥ 2.
