# History of ROCLOUD and known issues of version 2.3

## Lineage

| Version | Location | Status |
|---|---|---|
| ROCLOUD 2.0, 2.1, 2.2 | `MAESTRIAtres/python_programs/Algoritmo_ROCloud_V2.*.py` | superseded, not migrated |
| ROCLOUD 2.3 (March 2022) | `legacy/ROCLoud_V2.3.py` | canonical for 2000-2020 (`MAESTRIAtres/800/NA`, 191 TCs; `800/EP`, 336 TCs) |
| 2025 extension | `legacy/rocloud_extension_2025.ipynb` | produced 2021-2024 (`NA_PA_ROC`, `EP_PA_ROC`) |
| RORB / RPB | `legacy/RORB.py` | IMERG V06B; to be migrated to IMERG V07 |
| Input preparation | notebooks `0_1_SEPARAR_HURDAT`, `0_2_Extraccion_2024`, `1_SELECCION_CICLONES`, `2_wind_profile_radii` in `1_ROCLOUD_Extensión` | logic to be rewritten in `src/rocloud` |

Original 2.x repository: https://github.com/apereze/MAESTRIAtres

## Known issues

Items marked *numerical* change results and are only addressed in 3.0.0, after the
2.3.1 refactor reproduces the references.

1. **2000-2020 and 2021-2024 are not homogeneous** (numerical).
   - Outer radius: Pérez-Alarcón et al. (2021) for 2000-2020; a local W06
     implementation using only Vmax and latitude for 2021-2024.
   - Latitude cut-off: fixes north of 35°N are skipped in 2000-2020 and north of
     30°N in 2021-2024 (the notebook differs from `rocloud.py` in this line).
   - Output format: 14 tab-separated columns with `MWS` in km/h (2000-2020);
     16 comma-separated columns without `MWS` (2021-2024).
2. **Silent failures in the extension.** The notebook skips storms that raise
   errors without recording them. Its saved outputs show three North Atlantic
   failures: AL042021, AL152021 and AL082024 (32 of 35 storms written). In the
   eastern Pacific, `EP_PA_ROC` holds 64 files while `listadoEP.dat` lists 59, so
   part of that folder comes from another run.
3. **Distances as planar degrees × 111.1 km** (numerical). Zonal distances are
   overestimated by about 1/cos φ (≈ 10 % at 25°N); the search circle is built in
   degrees too, and the cloud centroids used by the dispersion D are planar
   centroids in longitude-latitude (geopandas warns about it).
4. **Asymmetry with empty quadrants** (numerical). `radio_prom` ignores quadrants
   with radius 0 but `assym` keeps them, so A = 1.0 whenever a quadrant is empty.
5. **Hard-coded IR grid.** `convcoor` assumes pixel (0, 0) at 130°W, 0°N with
   Δlon = 0.036392212° and Δlat = 0.036388397°. The images actually start at
   129.998°W, 0.018°S (native indices 1374 and 1648) with Δlon = 0.0363783° and
   Δlat = 0.0363846°, so legacy coordinates sit about 0.018° (≈ 2 km) north of
   the true ones and drift eastward up to 0.044° (≈ 1 pixel) at 10°W; between
   80 and 100°W the error is 1-2 km. Measured with
   `scripts/inspect_mergir_grid.py` and `scripts/compare_ir_crop.py`. A different
   crop would shift every polygon without raising an error.
6. **Fixed domain.** The IR crop and the quadrant boxes span 130°W-10°W and
   0°-40°N; storms in the central Pacific and the rest of each track are
   excluded.
7. **Image time.** Only the HH:00 image of each hourly file is used; 2000-2020
   includes non-synoptic fixes, the extension filters them.
8. **Units.** `MWS` is km/h everywhere: in the per-storm files (46.25 = 25 kt)
   and in the published database, where it is truncated to an integer (46, 55,
   101, 175 for Alex 2010). The README of the dataset, the 2024 article and
   `itchi.rocloud` (`"mws": "vmax_kt"`) call it knots, which overstates Vmax by a
   factor 1.85. ROCLOUD 3 writes integer knots (`output.mws: kt`).
9. **Coldest pixels discarded when nothing is missing.** The reader turns the
   masked array into a plain array, so missing pixels hold -9999 K. `correc`
   replaces the minimum by the second minimum minus 1 and `bina` then sets the
   minimum to background. With missing pixels this removes only them; in an image
   without missing pixels it removes the coldest valid pixels instead (a few
   pixels, negligible but not intended).
10. **Technical debt** without numerical effect: absolute `D:/` and `E:/` paths,
   `input()`, deprecated `applymap` and `GeoDataFrame.explode`, global variables,
   no tests or pinned environment.

## The published database files

`NA_TCSize_2000_2020.dat` and `EP_TCSize_2000_2020.dat` (Mendeley Data,
doi:10.17632/5bpzbwhynd.1; 191 and 336 storms, 4788 and 6993 records) follow
the layout reproduced by `rocloud` (`output.format: database`), with these
defects, all corrected in the files written by `rocloud`:

- within each day the hours are out of order (185 of 191 NA blocks, 325 of 336
  EP blocks; days are in order);
- fixes without ROCLOUD radii were removed, but the header kept the number of
  entries of PA21, so it does not match the records in 107 NA and 217 EP blocks;
- records end in `\r\r\n` and headers in `\r\n`;
- the README calls the file tab-delimited; it is fixed-width with spaces
  (156 characters per record) and says knots for `MWS` (see issue 8).

`rocloud` writes records in time order, a header that counts the records
written, CRLF line ends and, in version 3, every fix of the track with -9999
where there are no radii (`output.keep_missing_fixes`); `legacy_v23` drops
those fixes as the published files did.

## Article vs code (Perez-Estrada and Dominguez, 2024)

| Aspect | Article | Code 2.3 | ROCLOUD 3 |
|---|---|---|---|
| ITCZ band | 0-10°N | 0-15°N | 0-10°N (`legacy_v23` keeps 15°N) |
| Minimum cloud area | > 50 pixels ≈ 800 km² | ≥ 800 km² (docstring says 10 pixels) | 800 km², geodesic |
| `MWS` unit | knots | km/h | m/s internally, kt in output, unit in header |
| Quadrants | follow TC motion | fixed geographic boxes | geographic, by geodesic azimuth |
| Solidity denominator | area of the cumulus field | area of the 4-arc ROCLOUD polygon | convex hull; 2.3 value kept as `solidity_v23` |
| Period | 2000-2020 | 2000-2024 with two radius sources | 1998 onwards, one configuration |
