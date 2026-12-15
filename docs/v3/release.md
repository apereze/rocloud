# Release of ROCLOUD 3.0.0 and of the version 3 database

Checklist for the release (planned 2026-12-16, after the quality control) and
the texts for GitHub, Zenodo and Mendeley Data. Items in brackets are filled in
on the day.

## Before the release

1. Zenodo: log in with GitHub at zenodo.org, *GitHub* tab, switch on
   `apereze/rocloud`. Zenodo archives a release and mints its DOI only if the
   repository is switched on **before** the release is published.
2. Production run finished from the masks; `python scripts/qc_run.py
   outputs/v3_full`; failed fixes re-run (same command) until the failures left
   are explained (no image, no IMERG).
3. Decision on `rpb.min_inside_fraction` written in `impacts.md` (V8) and in
   `configs/default.yaml`; if it changes, final run again from the masks.
4. Fill the `[TO CONFIRM]` / `[TO COMPLETE]` items of
   `docs/database_README_v3.txt` and `docs/v3/impacts.md` (V9) with the
   numbers of `qc_summary.txt`.
5. `python -m pytest` on the release commit: all tests pass.

## Version 3.0.0 in the code

- `src/rocloud/__init__.py`: `__version__ = "3.0.0"`.
- `CITATION.cff`: `version: 3.0.0`, `date-released: [YYYY-MM-DD]`.
- `CHANGELOG.md`: rename `[Unreleased]` to `[3.0.0] - [YYYY-MM-DD]` and add a
  short summary at its top (the text of the GitHub release below).
- `README.md`: status box → "ROCLOUD 3.0.0 released; database v3 on Mendeley
  Data ([DOI])".

## Merge and tag

```bash
git switch v3 && git pull
python -m pytest
git switch main && git pull
git merge --no-ff v3 -m "ROCLOUD 3.0.0"
git tag -a v3.0.0 -m "ROCLOUD 3.0.0"
git push origin main --tags
```

Then on GitHub: *Releases → Draft a new release*, tag `v3.0.0`, title
"ROCLOUD 3.0.0", the text below, and attach the two basin files and
`database_README_v3.txt`. Publishing it triggers Zenodo; copy the DOI badge
into the README and `CITATION.cff` (`identifiers`) in a follow-up commit.

## Text of the GitHub release (also Zenodo description)

ROCLOUD 3.0.0 computes the outer size of tropical cyclones from infrared cloud
tops (GPM MERGIR, 4 km, half hourly) for whole best tracks from 1998, together
with shape metrics and the radius of the moderate precipitation band (IMERG V07).

Changes from ROCLOUD 2.3 (Perez-Estrada & Dominguez, 2024), each one an option
measured against 2.3 in `docs/v3/impacts.md`:

- Tracks from IBTrACS v04r01 (NHC records), storms selected with the criterion
  of the 2.3 database, whole tracks up to 35N, 1998-2025.
- Outer radius r_out from the Willoughby et al. (2006) wind profile with the
  configuration of Pérez-Alarcón et al. (2021), computed the same way for every
  year (the same R_W06 as ITCHI).
- Image window around each fix instead of a fixed crop; geodesic distances,
  search circle and arcs; quadrants by azimuth.
- ITCZ band 0-10N applied on the pixels; inside rule for clouds that only touch
  the search circle; no polygon repair (independent of the GEOS version).
- Empty quadrants take r_out; dispersion over r_out; solidity over the convex
  hull of the clouds (Zhou & Matyas, 2021).
- RPB from IMERG Final V07 averaged over the hour centred on the fix.
- Database records of 168 characters (number of quadrants with cloud and origin
  of each radius added), wind in knots, every fix of the track listed.
- Package with tests, configuration files, command line (`rocloud run`,
  `fetch-rain`), quality control (`scripts/qc_run.py`) and comparison tools.

`configs/experiments/legacy_v23.yaml` still reproduces the published 2.3
database in the regression cases.

## Mendeley Data, version 3 of the dataset

New version of doi:10.17632/5bpzbwhynd (keeps the record; the new version gets
its own DOI). Files: `NA_TCSize_1998_2025.dat`, `EP_TCSize_1998_2025.dat`,
`README.txt` (= `docs/database_README_v3.txt`). Description (short):

> Six-hourly outer size of North Atlantic and Eastern Pacific tropical cyclones
> over the Middle Americas, 1998-2025, from infrared cloud tops (ROCLOUD) and
> moderate precipitation (RPB), with asymmetry, dispersion and solidity.
> Version 3 of the dataset is produced with ROCLOUD 3.0.0 ([Zenodo DOI]); see
> README.txt for the format and the changes with respect to versions 1 and 2.

License as the earlier versions (CC BY-NC 4.0).
