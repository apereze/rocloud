# ROCLOUD: Radius of the Outermost CLOUD of tropical cyclones

[![DOI](https://zenodo.org/badge/github/1487369051.svg)](https://doi.org/10.5281/zenodo.25255323)

ROCLOUD estimates the outer size of a tropical cyclone (TC) from the extent of its
cloud bands. For every best-track fix it reads the NCEP/CPC GPM MERGIR 4 km
infrared image, keeps the cold cloud tops (Tb < 233 K, area ≥ 800 km²) that
intersect a search circle given by a radial wind profile, removes the clouds that
belong to the intertropical convergence zone (ITCZ), and reports the outermost
cloud radius in four quadrants, their mean (Rp), and three shape metrics:
asymmetry (A), dispersion (D) and solidity (S).

Version 2.3 produced the database described in Perez-Estrada and Dominguez (2024)
for 191 North Atlantic and 336 eastern North Pacific TCs over the Middle Americas
(2000-2020). This repository freezes that version (tag `v2.3.0`), keeps it
reproducible (`v2.3.1`, `configs/experiments/legacy_v23.yaml`) and is the home of
ROCLOUD 3: whole tracks from IBTrACS (1998 onwards), outer radius from the
Willoughby et al. (2006) wind profile, geodesic distances, ITCZ band 0-10°N,
quadrants by azimuth, and the radius of the precipitation band (RPB) from IMERG V07.

> **Status.** ROCLOUD 3.0.0 (`configs/default.yaml`) produced the version 3
> database, 1998-2025 (822 storms, 21 635 fixes; format and method in
> [docs/database_README_v3.txt](docs/database_README_v3.txt)). What changed from
> 2.3 and how much it matters: [docs/v3/impacts.md](docs/v3/impacts.md).

## Data

Inputs, all available online:

| Input | Source | Access |
|---|---|---|
| Best tracks | IBTrACS v04r01 (NCEI; NHC records), [doi:10.25921/82ty-9e16](https://doi.org/10.25921/82ty-9e16) | HTTPS, no account; files in `data/raw/tracks` |
| Infrared imagery | GPM_MERGIR.1, NCEP/CPC 4 km merged IR, half hourly, 60°S-60°N, 1998 onwards ([doi:10.5067/P4HZB9N27EKU](https://doi.org/10.5067/P4HZB9N27EKU)) | NASA Earthdata (OPeNDAP), free account |
| Precipitation (RPB) | GPM IMERG Final V07 half hourly, June 2000 to September 2025 ([doi:10.5067/GPM/IMERG/3B-HH/07](https://doi.org/10.5067/GPM/IMERG/3B-HH/07)) | NASA Earthdata (OPeNDAP, DAP4), free account |
| Outer radius | computed (W06 profile, Pérez-Alarcón et al. 2021); 2000-2020 files of PA21 only in the regression | — |

Earthdata credentials go in `~/.netrc` (Linux/WSL) and must never be committed.

Output: the database is published on Mendeley Data. Version 3 (ROCLOUD 3.0.0,
1998-2025): [doi:10.17632/5bpzbwhynd.3](https://doi.org/10.17632/5bpzbwhynd.3),
CC BY 4.0. Version 1 (ROCLOUD 2.3, 2000-2020):
[doi:10.17632/5bpzbwhynd.1](https://doi.org/10.17632/5bpzbwhynd.1), CC BY-NC 4.0.
The software of each release is archived on Zenodo
([doi:10.5281/zenodo.25255323](https://doi.org/10.5281/zenodo.25255323)).

Data contacts: Adolfo Perez-Estrada, apereze@atmosfera.unam.mx (UNAM) and
aperezest@icloud.com (external).

## Getting Started

### Requirements

Linux or Windows Subsystem for Linux (WSL 2), [Miniforge](https://github.com/conda-forge/miniforge)
and git.

```bash
git clone git@github.com:apereze/rocloud.git
cd rocloud
conda env create -f environment.yml
conda activate rocloud
pip install -e ".[dev]"
python -m pytest
```

### Running

From the repository root, with the environment active. ROCLOUD 3, the whole
database (IBTrACS basin files in `data/raw/tracks`):

```bash
# IR and RPB in one pass (downloads what is missing, stores only masks)
rocloud run --config configs/default.yaml \
    --tracks data/raw/tracks/IBTrACS.NA.v04r01.nc data/raw/tracks/IBTrACS.EP.v04r01.nc \
    --years 1998 2025 --out outputs/v3_full --workers 4
# or: IR first and the IMERG masks at the same time, then the run above
rocloud run --config configs/experiments/v3_without_rpb.yaml ...   # IR only
rocloud fetch-rain --config configs/default.yaml --tracks ... --years 1998 2025
python scripts/qc_run.py outputs/v3_full          # quality control of a run
```

`--select` keeps the storms listed in a file (one ATCF identifier per line).
ROCLOUD 2.3, as published (regression input):

```bash
rocloud run --config configs/experiments/legacy_v23.yaml \
    --tracks tests/data/regression/alex2010_pa21_block.dat --out outputs/database
```

The default output is the layout of the published database: one file per
basin (`NA_TCSize_<first>_<last>.dat`, `EP_...`), one block per storm with a
HURDAT2-style header and fixed-width records (date, time, position, MWS, CPSL,
ROCLOUD radii, Rp, A, D, S, RPB radii; version 3 adds the number of quadrants
with cloud and the origin of each radius, see `docs/database_README_v3.txt`).
`rocloud run` also writes `rocloud_fixes.csv` (every column of every fix, with
quality flags and errors), a log (`rocloud.log`) and, if any fix failed,
`<storm>_errors.csv`. How each part of
the method is implemented is explained in [docs/architecture.md](docs/architecture.md).
`legacy/ROCLoud_V2.3.py` is kept unchanged for reference only.

## Publications

- Perez-Estrada, A., C. Dominguez, and F. Nieto-Garcia, 2026: ROCLOUD 3.0.0
  (software). Zenodo, https://doi.org/10.5281/zenodo.25255323
- Perez-Estrada, A., and C. Dominguez, 2024: A database for the outer sizes of
  tropical cyclones over the Middle Americas. *Data in Brief*, **57**, 111179,
  https://doi.org/10.1016/j.dib.2024.111179
- Perez-Estrada, A., C. Dominguez, and F. Nieto-Garcia, 2024: A database for the
  outer sizes of tropical cyclones over the Middle Americas (V1). Mendeley Data,
  https://doi.org/10.17632/5bpzbwhynd.1
- Perez-Estrada, A., C. Dominguez, and F. Nieto-Garcia, 2026: A database for the
  outer sizes of tropical cyclones over the Middle Americas (V3, 1998-2025).
  Mendeley Data, https://doi.org/10.17632/5bpzbwhynd.3

## Contributing

Work happens on feature branches merged into `main` through pull requests. Code
follows black, isort and ruff (line length 88); `legacy/` is excluded from all
formatters and must not be edited. Every change that alters numerical results
needs a CHANGELOG entry and a new version. There is no CI: run `python -m pytest`
before every commit that touches `src/` and before every tag.

## Notes

- The `MWS` column of the 2000-2020 database is in km/h (truncated to integers
  in the published files), although the article and the dataset README label it
  as knots. ROCLOUD 3 writes knots. Other defects of the published files are
  listed in `docs/historial/README.md`.
- The 2021-2024 extension is not homogeneous with 2000-2020 (different outer
  radius and latitude cut-off). Details in `docs/historial/README.md`.
- Since October 2026 MERGIR is served from Earthdata Cloud; scripts that point to
  `disc2.gesdisc.eosdis.nasa.gov` no longer work. ROCLOUD 3 asks the OPeNDAP
  service for each window with one DAP4 request (`rocloud.dap`); opening the
  granules with netCDF-C is about 8 times slower and fails more often under load.
- Downloaded images are not kept: only the cloud and rain masks of each window
  (`data/interim/cloud_masks`, `data/interim/rain_masks`, tens of kB per fix),
  which is all a re-run with the same thresholds needs.

## Authors

- Adolfo Perez-Estrada (Posgrado en Ciencias de la Tierra, UNAM): algorithm design,
  software, validation. apereze@atmosfera.unam.mx, aperezest@icloud.com
- Christian Dominguez (Instituto de Ciencias de la Atmósfera y Cambio Climático, UNAM):
  conceptualization, validation, supervision.
- Felix Nieto-Garcia: co-author of the 2.x code.

## License

Code: MIT, see [LICENSE](LICENSE). Database: CC BY 4.0 (version 3); version 1 was
published under CC BY-NC 4.0.

## Acknowledgments

Albenis Pérez-Alarcón provided the outer TC sizes from radial wind profiles used
as input in version 2.3. Funding: UNAM-PAPIIT IA101222; CONAHCyT scholarship
1035181 (A. Perez-Estrada). README structure from
[danielecook's template](https://gist.github.com/danielecook/94272f387d3366070d2546e2eadefe57).
