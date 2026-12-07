# ROCLOUD: Radius of the Outermost CLOUD of tropical cyclones

ROCLOUD estimates the outer size of a tropical cyclone (TC) from the extent of its
cloud bands. For every best-track fix it reads the NCEP/CPC GPM MERGIR 4 km
infrared image, keeps the cold cloud tops (Tb < 233 K, area ≥ 800 km²) that
intersect a search circle given by a radial wind profile, removes the clouds that
belong to the intertropical convergence zone (ITCZ), and reports the outermost
cloud radius in four quadrants, their mean (Rp), and three shape metrics:
asymmetry (A), dispersion (D) and solidity (S).

Version 2.3 produced the database described in Perez-Estrada and Dominguez (2024)
for 191 North Atlantic and 336 eastern North Pacific TCs over the Middle Americas
(2000-2020). This repository freezes that version (tag `v2.3.0`) and is the home
of ROCLOUD 3, which will cover every TC track with MERGIR coverage (1998 onwards)
with geodesic distances and a homogeneous outer radius.

> **Status.** `v2.3.0` contains the original code in `legacy/` and the regression
> references. The installable package (`src/rocloud`) is under construction.

## Data

Inputs, all available online:

| Input | Source | Access |
|---|---|---|
| Best tracks | HURDAT2 (NHC) and IBTrACS v04r01 (NCEI) | HTTPS, no account |
| Infrared imagery | GPM_MERGIR.1, NCEP/CPC 4 km merged IR, half hourly, 60°S-60°N, 1998 onwards ([doi:10.5067/P4HZB9N27EKU](https://doi.org/10.5067/P4HZB9N27EKU)) | NASA Earthdata (OPeNDAP), free account |
| Precipitation (RPB) | GPM IMERG V07 half hourly | NASA Earthdata, free account |
| Outer radius, 2000-2020 (v2.3 only) | Pérez-Alarcón et al. (2021) | regression input only |

Earthdata credentials go in `~/.netrc` (Linux/WSL) and must never be committed.

Output: the ROCLOUD 2.3 database (2000-2020) is published on Mendeley Data,
[doi:10.17632/5bpzbwhynd.1](https://doi.org/10.17632/5bpzbwhynd.1), under CC BY-NC 4.0.
Each ROCLOUD 3 release of the database will be archived on Zenodo with its own DOI.
Archived data are kept indefinitely; there is no deletion date.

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

`legacy/ROCLoud_V2.3.py` is kept unchanged for reference and is not meant to be
run as is: it reads hard-coded Windows paths and asks for the basin with `input()`.
Command-line scripts for ROCLOUD 3 will be documented here as they are added.

## Publications

- Perez-Estrada, A., and C. Dominguez, 2024: A database for the outer sizes of
  tropical cyclones over the Middle Americas. *Data in Brief*, **57**, 111179,
  https://doi.org/10.1016/j.dib.2024.111179
- Perez-Estrada, A., C. Dominguez, and F. Nieto-Garcia, 2024: A database for the
  outer sizes of tropical cyclones over the Middle Americas (V1). Mendeley Data,
  https://doi.org/10.17632/5bpzbwhynd.1

## Contributing

Work happens on feature branches merged into `main` through pull requests. Code
follows black, isort and ruff (line length 88); `legacy/` is excluded from all
formatters and must not be edited. Every change that alters numerical results
needs a CHANGELOG entry and a new version. There is no CI: run `python -m pytest`
before every commit that touches `src/` and before every tag.

## Notes

- The `MWS` column of the 2000-2020 database is in km/h (46.25 = 25 kt), although
  the 2024 article labels it as knots.
- The 2021-2024 extension is not homogeneous with 2000-2020 (different outer
  radius and latitude cut-off). Details in `docs/historial/README.md`.
- Since October 2026 MERGIR is served from Earthdata Cloud; scripts that point to
  `disc2.gesdisc.eosdis.nasa.gov` no longer work.

## Authors

- Adolfo Perez-Estrada (Posgrado en Ciencias de la Tierra, UNAM): algorithm design,
  software, validation. apereze@atmosfera.unam.mx, aperezest@icloud.com
- Christian Dominguez (Instituto de Ciencias de la Atmósfera y Cambio Climático, UNAM):
  conceptualization, validation, supervision.
- Felix Nieto-Garcia: co-author of the 2.x code.

## License

Code: MIT, see [LICENSE](LICENSE). Published database: CC BY-NC 4.0.

## Acknowledgments

Albenis Pérez-Alarcón provided the outer TC sizes from radial wind profiles used
as input in version 2.3. Funding: UNAM-PAPIIT IA101222; CONAHCyT scholarship
1035181 (A. Perez-Estrada). README structure from
[danielecook's template](https://gist.github.com/danielecook/94272f387d3366070d2546e2eadefe57).
