A database for the outer sizes of tropical cyclones over the Middle Americas
Version 3 (ROCLOUD 3.0.0), 1998-2025
Authors: Adolfo Perez-Estrada(1), Christian Dominguez(2) & Felix Nieto-Garcia(3)

(1) Posgrado en Ciencias de la Tierra, Universidad Nacional Autónoma de México
    (UNAM), Mexico City, Mexico
(2) Instituto de Ciencias de la Atmósfera y Cambio Climático (ICAyCC), UNAM,
    Mexico City, Mexico
(3) Universidad Nacional Autónoma de México (UNAM), Mexico City, Mexico

822 storms (341 North Atlantic, 481 Eastern Pacific including 1 Central
Pacific) and 21 635 fixes; ROCLOUD radii in 21 593 fixes (99.8 %), RPB in
17 084 of the 20 143 fixes with IMERG V07 Final coverage.
IBTrACS v04r01 basin files downloaded on 2026-12-14.
Software DOI: https://doi.org/10.5281/zenodo.25255323

CONTENT

Two fixed-width text files, one per basin:

  NA_TCSize_1998_2025.dat   North Atlantic (AL storms)
  EP_TCSize_1998_2025.dat   Eastern Pacific (EP and CP storms)

They hold the location, maximum wind, central pressure, outer size by quadrant
(ROCLOUD, from infrared cloud tops), shape metrics and size of the moderate
precipitation by quadrant (RPB) of the tropical cyclones (TCs) of the North
Atlantic and the Eastern Pacific whose tracks pass through the region of the
Middle Americas, 1998-2025. A storm is included when at least 3 of its
best-track fixes lie in 130-60W, 10-35N; its whole track is kept, ending
before its first fix north of 35N. A storm that crosses between basins is
listed once, in the file of its identifier. Fixes are the 00, 06, 12 and 18
UTC records of the NHC best track (HURDAT2, read from IBTrACS v04r01) plus the
special records at other hours (landfall, intensity maximum); the 3-hourly
positions interpolated by IBTrACS are not used.

FORMAT

Each storm starts with a header line, as in HURDAT2:

  AL012010,               ALEX,     32,

  AL012010 : ATCF identifier (AL Atlantic, EP Eastern Pacific,
             CP Central Pacific)
  ALEX     : name
  32       : number of fix lines that follow

followed by one line per fix, 168 characters, fixed width (columns are
separated by spaces only because of the widths; read them by position):

  chars    format  field
  1-8      YYYYMMDD  date (UTC)
  11-14    hhmm      time (UTC)
  15-21    %7.1f     latitude (degrees, north positive)
  22-28    %7.1f     longitude (degrees, east positive; west negative)
  29-32    %4d       maximum sustained wind (knots, 1-minute mean, NHC)
  33-38    %6d       minimum central pressure (hPa)
  39-48    %10.2f    ROCLOUD radius, northeast quadrant (km)
  49-58    %10.2f    ROCLOUD radius, northwest quadrant (km)
  59-68    %10.2f    ROCLOUD radius, southwest quadrant (km)
  69-78    %10.2f    ROCLOUD radius, southeast quadrant (km)
  79-88    %10.2f    ROCLOUD mean radius Rp (km)
  89-94    %6.2f     asymmetry A
  95-100   %6.2f     dispersion D
  101-106  %6.2f     solidity S
  107-116  %10.2f    RPB radius, northeast quadrant (km)
  117-126  %10.2f    RPB radius, northwest quadrant (km)
  127-136  %10.2f    RPB radius, southwest quadrant (km)
  137-146  %10.2f    RPB radius, southeast quadrant (km)
  147-156  %10.2f    RPB mean radius (km)
  157-162  %6d       number of quadrants with cloud (0-4)
  163-168  %6s       origin of each ROCLOUD quadrant radius, NE NW SW SE:
                     C cloud, W outer radius of the wind profile, - missing

Missing values are -9999 (-9999.00 in the 10-character columns). Every fix of
a selected track is listed: a fix without image, without IMERG coverage or
north of 35N has its radii as -9999.

Known limitations:
- 42 fixes of 7 Eastern Pacific storms near 180 degrees have no ROCLOUD radii
  (their image window crosses the antimeridian, which version 3.0.0 does not
  handle). They lie more than 4000 km from the Middle Americas.
- 1 734 fixes have no cloud in any quadrant (origin WWWW): their Rp equals
  r_out. Most are tropical depressions (1 534) and 1 670 are in the Eastern
  Pacific; 5 820 fixes have at least one quadrant without cloud. Filter by the
  last column when the cloud size itself is needed.
- 3 059 fixes with IMERG coverage have no rain region of at least 2.5 mm/h
  touching the ROCLOUD area (no RPB).

METHOD (summary; details in the software documentation)

ROCLOUD. Cloud tops are the pixels of the GPM merged IR brightness temperature
(NCEP/CPC, 4 km, half-hourly; the image closest to the fix) with Tb <= -40 C,
in a window of r_out + 10 degrees around the fix. r_out is the outer radius of
the Willoughby et al. (2006) wind profile with the configuration of Pérez-
Alarcón et al. (2021): the radius where the wind falls to 2 m/s. Clouds are
the external contours of the cold pixels (through the pixel centres) with at
least 800 km2 (geodesic area). A cloud counts if it touches the search circle
of radius r_out and at least 25 % of its area, or 5000 km2 of it, lies inside
the circle, or it covers the storm centre. Cloud in the band 0-10N is taken as
ITCZ convection and removed, except in a notch below the storm, when the
search circle reaches the band. The radius of a quadrant is the geodesic
distance from the centre to the farthest cloud vertex whose geodesic azimuth
falls in the quadrant; a quadrant without cloud takes r_out (letter W).

Rp is the mean of the four quadrant radii (empty quadrants included with
r_out). Shape metrics (Zick & Matyas, 2016; Zhou & Matyas, 2021), from the
clouds kept for the fix:

  A = (Rmax - Rmin) / Rmax over the four quadrant radii, 0 to 1. Imbalance of
      the outermost cloud extent between quadrants (not of cloud area).
  D = sum over clouds i of (a_i / sum a) (d_i / r_out), with a_i the geodesic
      area of cloud i and d_i the geodesic distance from the centre to its
      centroid. Area-weighted mean distance of the cloud mass, in units of
      r_out: D > 1 when most of the cloud area lies beyond r_out. It does not
      describe the azimuthal distribution.
  S = sum of a_i / area of the convex hull of all the clouds of the fix
      (Lambert azimuthal equal-area projection centred on the fix), 0 to 1.
      Compactness: near 1 for one compact cloud mass, low for separate bands
      or scattered clouds.

Notes for users. (1) A quadrant without cloud takes r_out, which is usually
larger than the cloud radii (medians 742 and 620 km): an empty quadrant raises
Rp and changes A, and a fix without any cloud (origin WWWW) has Rp = r_out and
A = 0, which does not mean symmetry. Use the last column to keep only cloud
radii (C) when the cloud size itself is studied. (2) r_out depends only on the
maximum wind and the latitude, so D carries part of that dependence through
its denominator. (3) D and S are -9999 when the fix has no cloud. (4) S of
version 3 is not comparable with S of version 2.3, whose denominator was the
area of the four quadrant arcs.

RPB. Pixels of GPM IMERG Final V07 with a mean rate >= 2.5 mm/h over the hour
centred on the fix (two half-hourly fields) in the same window; external
contours of more than 20 points that touch the area of the ROCLOUD radii (four
geodesic arcs; a rain region that touches it counts whole, as in 2.3); ITCZ
removed as for ROCLOUD; radius by quadrant as for ROCLOUD, 0 for a quadrant
without rain; the mean is that of the positive quadrant radii. IMERG V07
Final covers 2000-06-01 to 2025-09-30 (its production ended there; V08 Final
is not yet published): fixes outside those dates have no RPB (-9999).

CHANGES WITH RESPECT TO VERSIONS 1 AND 2 OF THE DATASET (ROCLOUD 2.3)

Version 1 (2000-2020) is described in Perez-Estrada & Dominguez (2024);
version 2 extended it to 2000-2024 with the same method.

- 1998-2025 instead of 2000-2020 (version 1) or 2000-2024 (version 2); tracks
  from IBTrACS (NHC best track); r_out computed from the wind profile for
  every year instead of read from files.
- Whole tracks up to 35N; windows around each fix instead of a fixed crop of
  0-40N, 130-10W.
- Geodesic distances, circle and arcs (2.3: degrees x 111.1 km).
- ITCZ band 0-10N, applied on the pixels, without the cut at 15.1N when the
  search circle does not reach the band.
- Inside rule for clouds that only touch the search circle.
- Quadrants by azimuth (2.3: geographic boxes limited to 130-10W, 0-40N).
- Empty quadrants take r_out; D over r_out; S over the convex hull.
- Maximum wind in knots (the 2.3 files hold truncated km/h although labelled
  knots); every fix of the track is listed, with -9999 where there are no
  radii (2.3 dropped them); records are 168 characters (2.3: 156).
- RPB from IMERG V07 over one hour centred on the fix (2.3: IMERG V06B, the
  half hour starting at the fix).

SOFTWARE

ROCLOUD 3.0.0, https://github.com/apereze/rocloud, https://doi.org/10.5281/zenodo.25255323

REFERENCES

Knapp, K. R., Kruk, M. C., Levinson, D. H., Diamond, H. J., & Neumann, C. J.
(2010). The International Best Track Archive for Climate Stewardship
(IBTrACS): Unifying tropical cyclone best track data. Bulletin of the American
Meteorological Society, 91, 363-376. https://doi.org/10.1175/2009BAMS2755.1

IBTrACS Project, Version 4 (v04r01). NOAA National Centers for Environmental
Information. https://doi.org/10.25921/82ty-9e16

GPM IMERG Final Precipitation L3 Half Hourly 0.1 degree x 0.1 degree V07
(GPM_3IMERGHH). NASA GES DISC. https://doi.org/10.5067/GPM/IMERG/3B-HH/07

Janowiak, J., Joyce, B., & Xie, P. (2017). NCEP/CPC L3 Half Hourly 4km Global
(60S-60N) Merged IR V1 (GPM_MERGIR). NASA GES DISC.
https://doi.org/10.5067/P4HZB9N27EKU

Landsea, C. W., & Franklin, J. L. (2013). Atlantic Hurricane Database
Uncertainty and Presentation of a New Database Format. Monthly Weather Review,
141(10), 3576-3592. https://doi.org/10.1175/MWR-D-12-00254.1

Pérez-Alarcón, A., Sorí, R., Fernández-Alvarez, J. C., Nieto, R., & Gimeno, L.
(2021). Comparative climatology of outer tropical cyclone size using radial
wind profiles. Weather and Climate Extremes, 33, 100366.
https://doi.org/10.1016/j.wace.2021.100366

Perez-Estrada, A., & Dominguez, C. (2024). Data in Brief, 57, 111179.
https://doi.org/10.1016/j.dib.2024.111179

Willoughby, H. E., Darling, R. W. R., & Rahn, M. E. (2006). Parametric
representation of the primary hurricane vortex. Part II: A new family of
sectionally continuous profiles. Monthly Weather Review, 134, 1102-1120.
https://doi.org/10.1175/MWR3106.1

Zhou, Y., & Matyas, C. J. (2021). Regionalization of precipitation associated
with tropical cyclones using spatial metrics and satellite precipitation.
GIScience & Remote Sensing, 58, 542-561.
https://doi.org/10.1080/15481603.2021.1908675

Zick, S. E., & Matyas, C. J. (2016). A shape metric methodology for studying
the evolving geometries of synoptic-scale precipitation patterns in tropical
cyclones. Annals of the American Association of Geographers, 106(6),
1217-1235. https://doi.org/10.1080/24694452.2016.1206460