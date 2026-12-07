# Regression references (ROCLOUD 2.3)

Frozen pairs of input and output used to check that the refactored package
reproduces ROCLOUD 2.3. SHA-256 sums in `SHA256SUMS`; the files keep their
original CRLF line endings.

| File | Origin | Rows | Format |
|---|---|---|---|
| `alex2010_input.dat` | rows of block `AL012010` in `MAESTRIAtres/NATL_TCSize_2000-2020.dat` (Pérez-Alarcón et al., 2021) | 32 | comma separated, 12 columns: `date time lat lon MWS CPSL ERMWS R34 R50 R64 R100 TCOR`; `MWS` in km/h, `TCOR` (outer radius) in km |
| `alex2010_v23.dat` | `MAESTRIAtres/800/NA/AL012010.dat`, written by `ROCLoud_V2.3.py` | 32 | tab separated, 14 columns: `date time lat lon MWS CPSL rne rnw rsw rse Rp A D S` |
| `john2024_input.dat` | `1_ROCLOUD_Extensión/EP_PA/EP112024.dat`; outer radius from the local W06 in `2_wind_profile_radii.ipynb` | 28 | as the Alex input; `MWS` in m/s, R34-R100 empty |
| `john2024_v23.dat` | `1_ROCLOUD_Extensión/EP_PA_ROC/EP112024.dat`, written by `rocloud.ipynb` | 28 | comma separated, 16 columns: `dd mm yy hh lat lon R34 R rne rnw rsw rse Rp A D S` |

Missing values are `-9999`. Radii in km; A, D, S dimensionless.

Caveats:

- `alex2010_input.dat` is a reconstruction. ROCLOUD 2.3 read
  `D:/S7/NA/AL012010.dat`, produced by `legacy/Separar_textos.py` from the same
  block; the rows are copied verbatim, but the original file was not available
  for comparison.
- `john2024_v23.dat` was produced by the notebook, which skips fixes north of
  30°N. John 2024 never reaches 30°N, so the reference is not affected.
- The IR images (`D:/IR/merg_YYYYMMDDHH_4km-pixel.nc4.nc4`, 130°W-10°W, 0°-60°N)
  are not stored here; they are rebuilt from Earthdata in a later step.

What each case exercises: Alex 2010 covers the ITCZ branch with the TC north of
15°N, landfall and non-synoptic fixes (1500 and 0200 UTC); John 2024 has 11 fixes
south of 15°N (ITCZ cut active) and was run with pandas ≥ 2.
