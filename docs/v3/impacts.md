# From ROCLOUD 2.3 to 3.0: what changed and how much it matters

ROCLOUD 3.0 keeps the idea of version 2.3: the outer size of a tropical cyclone
is the extent of its cold cloud tops (Tb ≤ −40 °C, clouds of at least 800 km²)
that reach a search circle given by a radial wind profile. What changes is how
each step is done, so that the method can run on every fix of every track from
1998 onwards with public inputs and the same rules everywhere.

Each change was introduced as a configuration option and measured against an
exact reproduction of 2.3 (`configs/experiments/legacy_v23.yaml`), first on the
60 fixes of Alex 2010 and John 2024 and then on the whole database. The tools
used are in `scripts/` (`compare_configs.py`, `compare_with_v23.py`,
`explain_fix_change.py`, `plot_fix.py`, `qc_run.py`).

## What changed and why

| | ROCLOUD 2.3 | ROCLOUD 3.0 | Why |
|---|---|---|---|
| Period and tracks | 2000-2020 (dataset version 1), 2000-2024 (version 2); lists of storms | 1998-2025 from IBTrACS v04r01 (NHC best track): storms with at least 3 fixes in 130-60°W, 10-35°N, whole track up to 35°N | One public source and one explicit rule for every year |
| Outer radius r_out | Read from the files of Pérez-Alarcón et al. (2021) | Computed for every fix with the Willoughby et al. (2006) profile in the configuration of Pérez-Alarcón et al. (2021), wind of 2 m/s | Same method every year; it reproduces the published files within 3 km |
| Image | Fixed crop, 0-40°N, 130-10°W | Window of r_out + 10° around each fix | Any position of the track |
| Distances | Degrees × 111.1 km | Geodesic (WGS84) | The planar rule overestimates east-west distances away from the equator |
| ITCZ | Wider band, with the cut of the 2.3 code | Band 0-10°N removed on the pixels, except below the storm | Closer to the usual position of the ITCZ over the eastern Pacific |
| Clouds that touch the circle | Count whole | Count if at least 25 % of their area (or 5000 km²) is inside the circle, or they cover the centre | Distant systems that only graze the circle do not set the radius |
| Quadrants | Geographic boxes inside the fixed domain | Geodesic azimuth from the centre | Valid at any position |
| Quadrant without cloud | Radius 0 | r_out, flagged `W` in the database | Rp exists for every processed fix; users can filter the flag |
| Dispersion D | Over the radius of each cloud's quadrant | Over r_out (Zick and Matyas, 2016) | One reference distance for all clouds |
| Solidity S | Over the area of the four quadrant arcs | Over the convex hull of the clouds (Zhou and Matyas, 2021) | The arcs include area without cloud |
| Precipitation band RPB | IMERG V06B, half hour starting at the fix | IMERG Final V07, mean of the hour centred on the fix (June 2000 to September 2025) | Current product, centred in time |
| Output | Wind in truncated km/h, fixes without radii dropped, 156 characters | Wind in knots, every fix listed, 168 characters with the number of cloudy quadrants and the origin of each radius | Complete and self-describing records |

## How much the size changes

On the 60 test fixes the net change of Rp is small on average (+11.6 km), but
the typical change of a single fix is about 50 km (maximum 341 km): the steps
move the radii in opposite directions and partly cancel. The change is a
redistribution between quadrants. The northern radii shrink (NE −39 km, NW −24
km), mainly because geodesic distances remove the east-west overestimate of 2.3.
The southern radii grow (SW +87 km, SE +23 km) because the search circle is now
geodesic and less cloud is taken as ITCZ convection; the rule for clouds that
only touch the circle takes part of it back.

| Step (applied in this order) | Mean change of Rp (km) |
|---|---|
| Geodesic distances | −23.6 |
| Geodesic search circle | +19.5 |
| ITCZ band up to 10°N | +20.7 |
| Rule for clouds that touch the circle | −30.2 |
| ITCZ removed only below 10°N, also when the circle misses the band | +25.1 |
| **All together** | **+11.6** |

The new denominators raise D (+0.09 on average; D can now exceed 1 when most of
the cloud lies beyond r_out) and S (+0.15). The computed r_out agrees with the
files used by 2.3 within 3.2 km, so it changes no radius by itself; its value is
that it can be computed for any year and any track.

Two storms illustrate the range. Alex 2010 grows by 15 km on average, the
balance described above. Patricia 2015 (14-20°N, near the coast of Mexico)
grows by 130 km, mostly to the southwest: 2.3 removed the cloud south of the
storm as ITCZ.

## The 3.0 database compared with 2.3 (2000-2020)

Pairs of fixes by storm and time, version 3.0 minus the published database:

| Variable | Pairs | Mean difference | Median | Mean absolute difference | Correlation |
|---|---|---|---|---|---|
| Rp (km) | 11 491 | +6.6 | −6.6 | 57.8 | 0.87 |
| A | 11 491 | −0.09 | 0.00 | 0.14 | 0.49 |
| D | 11 460 | 0.00 | −0.01 | 0.14 | 0.62 |
| S | 11 460 | +0.17 | +0.14 | 0.17 | 0.68 |
| RPB (km) | 10 118 | +10.8 | −8.1 | 115.7 | 0.74 |

The size keeps the 2.3 values without bias (r = 0.87). Asymmetry changes most,
because empty quadrants no longer count as zero; S is systematically higher
because of its new denominator, so S of the two versions should not be mixed.
RPB differs more because the rain product, its time window and the cloud area
it is tested against all changed.

The samples also differ. 521 of the 527 storms of 2.3 are in version 3.0; two of
the other six are the same systems under another identifier (the Pacific part
of Otto 2016 and Eleven-E 2010, which became Hermine) and four do not meet the
selection rule with the IBTrACS positions. Version 3.0 adds 103 storms in
2000-2020 that meet the rule but were not in the 2.3 lists; many are Atlantic
storms that recurve near Bermuda without approaching the Middle Americas.

## The 3.0 database

| | All | North Atlantic | Eastern Pacific |
|---|---|---|---|
| Storms | 822 | 341 | 481 (1 Central Pacific) |
| Fixes | 21 635 | 8 512 | 13 123 |
| Fixes with ROCLOUD radii | 21 593 (99.8 %) | 8 512 | 13 081 |
| Rp, median (5-95 %), km | 620 (292-909) | 631 (327-933) | 615 (264-886) |
| Fixes with RPB / with IMERG coverage | 17 084 / 20 143 | 7 629 / 7 914 | 9 455 / 12 229 |
| RPB / Rp, median (5-95 %) | 0.74 (0.32-1.23) | 0.73 (0.35-1.18) | 0.74 (0.30-1.27) |

The moderate rain band usually lies inside the cloud shield (RPB below Rp in
85 % of the fixes). Quadrants without cloud follow intensity: at least one in
49 % of the tropical depression fixes, 21 % of the tropical storm fixes and 2 %
of the hurricane fixes.

## Limitations

- Fixes whose image window crosses 180° are not processed (42 fixes of 7
  eastern Pacific storms, far from the Middle Americas).
- A quadrant without cloud takes r_out, usually larger than the cloud radii: it
  raises Rp and changes A. 1 734 fixes, mostly eastern Pacific depressions, have
  no cloud at all (Rp = r_out, A = 0). The origin of each radius is in the last
  column of the database.
- r_out depends only on the maximum wind and the latitude, so D shares part of
  that dependence through its denominator.
- In October the eastern Pacific ITCZ can lie between 10 and 12°N; part of the
  cloud counted south of storms in that season may be ITCZ convection.
- IMERG Final V07 ends on 30 September 2025: October-November 2025 have no RPB.
- A storm whose track starts north of 35°N and then moves south is not included.

## Reproducing ROCLOUD 2.3

`configs/experiments/legacy_v23.yaml` reproduces the published 2.3 database in
the regression cases (`tests/`). Every option of version 3.0 can be switched
back one at a time in a configuration file to see its effect on any storm.

## References

- Pérez-Alarcón, A., R. Sorí, J. C. Fernández-Alvarez, R. Nieto, and L. Gimeno,
  2021: Comparative climatology of outer tropical cyclone size using radial
  wind profiles. Weather Clim. Extremes, 33, 100366,
  https://doi.org/10.1016/j.wace.2021.100366
- Willoughby, H. E., R. W. R. Darling, and M. E. Rahn, 2006: Parametric
  representation of the primary hurricane vortex. Part II: A new family of
  sectionally continuous profiles. Mon. Wea. Rev., 134, 1102-1120,
  https://doi.org/10.1175/MWR3106.1
- Zhou, Y., and C. J. Matyas, 2021: Regionalization of precipitation associated
  with tropical cyclones using spatial metrics and satellite precipitation.
  GIScience & Remote Sensing, 58, 542-561,
  https://doi.org/10.1080/15481603.2021.1908675
- Zick, S. E., and C. J. Matyas, 2016: A shape metric methodology for studying
  the evolving geometries of synoptic-scale precipitation patterns in tropical
  cyclones. Ann. Am. Assoc. Geogr., 106, 1217-1235,
  https://doi.org/10.1080/24694452.2016.1206460
