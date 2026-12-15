"""Command line: ``rocloud fetch-ir`` and ``rocloud run``.

Examples (from the repository root, environment ``rocloud``)::

    rocloud fetch-ir --config configs/experiments/legacy_v23.yaml \\
        --tracks tests/data/regression/alex2010_pa21_block.dat
    rocloud run --config configs/experiments/legacy_v23.yaml \\
        --tracks NATL_TCSize_2000-2020.dat --select listadoNA.dat \\
        --out outputs/database --workers 4

``--tracks`` takes PA21 basin files (storm headers ``AL012010, ALEX, 32,``)
and/or single-storm files (identifier = file name, name ``UNNAMED``);
``--select`` keeps only the storms listed in a file (one identifier per line,
``AL012010`` or ``AL012010.dat``). With the ``database`` format the result is
one file per basin; other formats write one file per storm. Relative paths in
the configuration are relative to the current folder. The exit status is 1 if
any fix or storm failed (details in the log and in ``<storm>_errors.csv``).
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import pandas as pd

from . import __version__, imerg, io
from .config import load_config
from .mergir import prefetch
from .pipeline import run_storm
from .tracks import read_tracks, select_storms
from .wind_profile import apply_outer_radius

log = logging.getLogger("rocloud")


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", required=True, type=Path,
                        help="experiment YAML (merged over configs/default.yaml)")
    common.add_argument("--tracks", required=True, nargs="+", type=Path,
                        help="IBTrACS netCDF, PA21 basin or single-storm files")
    common.add_argument("--select", type=Path,
                        help="file with the storm identifiers to process")
    common.add_argument("--years", type=int, nargs=2, metavar=("FIRST", "LAST"),
                        help="storms whose first fix falls in these years")
    common.add_argument("--mws-unit", choices=["kt", "kmh", "ms"],
                        help="wind unit of the track files (default: tracks.mws_unit)")
    common.add_argument("--workers", type=int, default=4,
                        help="parallel processes (default 4)")

    parser = argparse.ArgumentParser(prog="rocloud", description=__doc__.split("\n")[0])
    parser.add_argument("--version", action="version", version=f"rocloud {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("fetch-ir", parents=[common],
                   help="download the IR images of the tracks into the cache")
    sub.add_parser("fetch-rain", parents=[common],
                   help="store the IMERG rain masks of the tracks (RPB), "
                        "independently of the IR")
    run = sub.add_parser("run", parents=[common], help="compute ROCLOUD")
    run.add_argument("--out", type=Path, help="output folder (default: paths.output)")
    run.add_argument("--format", choices=sorted(io.SUFFIX),
                     help="output format (default: output.format)")
    return parser


def drop_seen(tracks: pd.DataFrame, seen: set, path) -> pd.DataFrame:
    """Drop storms already read from an earlier track file and add the rest to
    ``seen``. IBTrACS basin files hold the whole track of every storm that
    entered the basin, so a storm that crosses between the Atlantic and the
    eastern Pacific (Otto 2016) is in both files with the same identifier; it
    is processed once, from the first file given."""
    ids = set(tracks["storm_id"].unique())
    again = sorted(ids & seen)
    if again:
        log.info("%s: %d storms already read from an earlier file: %s", path,
                 len(again), ", ".join(again))
    seen |= ids
    return tracks[~tracks["storm_id"].isin(again)]


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    cfg = load_config(args.config)
    if args.mws_unit:
        cfg["tracks"]["mws_unit"] = args.mws_unit
    out_dir = None
    if args.command == "run":
        if args.format:
            cfg["output"]["format"] = args.format
        out_dir = Path(args.out or cfg["paths"]["output"])
        out_dir.mkdir(parents=True, exist_ok=True)

    handlers = [logging.StreamHandler()]
    if out_dir is not None:
        handlers.append(logging.FileHandler(out_dir / "rocloud.log"))
    logging.basicConfig(level=logging.INFO, handlers=handlers, force=True,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log.info("rocloud %s, config %s (%s)", __version__, args.config, cfg["name"])

    selected = None
    if args.select:
        selected = {ln.strip().removesuffix(".dat")
                    for ln in args.select.read_text().splitlines() if ln.strip()}

    failed, n_storms, collected, seen = 0, 0, [], set()
    for path in args.tracks:
        try:
            all_tracks = read_tracks(path, mws_unit=cfg["tracks"]["mws_unit"])
        except Exception:
            log.exception("%s could not be read", path)
            failed += 1
            continue
        if selected is not None:
            all_tracks = all_tracks[all_tracks["storm_id"].isin(selected)]
        if args.years:
            first = all_tracks.groupby("storm_id")["time"].transform("min").dt.year
            all_tracks = all_tracks[first.between(*args.years)]
        all_tracks = select_storms(all_tracks, cfg)
        all_tracks = drop_seen(all_tracks, seen, path)
        log.info("%s: %d storms, %d fixes selected", path,
                 all_tracks["storm_id"].nunique(), len(all_tracks))
        if (all_tracks.attrs.get("format") == "ibtracs"
                and cfg["outer_radius"]["source"] == "track"):
            log.error("%s: IBTrACS has no outer radius; use outer_radius.source: w06",
                      path)
            failed += 1
            continue
        for storm_id, tracks in all_tracks.groupby("storm_id", sort=False):
            n_storms += 1
            if args.command == "fetch-rain":
                status = imerg.prefetch(apply_outer_radius(tracks, cfg), cfg,
                                        workers=args.workers)
                bad = [t for t, v in status.items() if v != "ok"]
                log.info("%s: %d rain masks (%d failed)", storm_id, len(status),
                         len(bad))
                failed += bool(bad)
                continue
            try:
                status = prefetch(tracks["time"], cfg, workers=args.workers)
                bad = {s: v for s, v in status.items() if v.startswith("error")}
                log.info("%s: %d fixes, %d images (%d failed)", storm_id, len(tracks),
                         len(status), len(bad))
                if args.command == "fetch-ir":
                    failed += bool(bad)
                    continue
                result, _ = run_storm(tracks, cfg, workers=args.workers)
                if cfg["output"]["format"] == "database":
                    collected.append(result)
                else:
                    log.info("%s -> %s", storm_id,
                             io.write(result, out_dir / storm_id, cfg))
                errors = result[result["error"] != ""]
                if len(errors):
                    errors.to_csv(out_dir / f"{storm_id}_errors.csv", index=False)
                    failed += 1
                    log.warning("%s: %d fixes failed", storm_id, len(errors))
            except Exception:  # one storm must not stop the others
                log.exception("%s failed", storm_id)
                failed += 1
    if collected:
        for written in io.write_database(collected, out_dir, cfg):
            log.info("database -> %s", written)
        # every column of every fix (QC flags, errors) next to the database
        fixes = out_dir / "rocloud_fixes.csv"
        pd.concat(collected, ignore_index=True).to_csv(fixes, index=False)
        log.info("fixes -> %s", fixes)
    log.info("done: %d of %d storms with failures", failed, n_storms)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
