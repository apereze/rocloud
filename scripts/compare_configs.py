"""Measure the effect of configuration changes on ROCLOUD results.

Runs the same storms with a base configuration and with each change, and
reports, per variable, how much the results move with respect to the base. With
``--cumulative`` the changes are applied one after another and each one is
compared with the previous step (its own effect), plus a final table of all of
them against the base. Reported per variable: fixes compared, mean difference, mean
and maximum absolute difference, share of fixes that change and fixes whose
missing status changes.

Examples (repository root, environment ``rocloud``):
    python scripts/compare_configs.py --change ir.grid=file
    python scripts/compare_configs.py --cumulative \\
        --change ir.grid=file --change itcz.lat_max_deg=10.0

``--set KEY=VALUE`` modifies the base itself (for example, to measure a step
on top of the changes already adopted). Without ``--tracks`` the two regression
storms are used (Alex 2010, John 2024).
Values are parsed as YAML (``10.0``, ``true``, ``kt``). Tables are printed in
Markdown and saved, with the per-fix differences, to ``outputs/diagnostics``.
"""

from __future__ import annotations

import argparse
import copy
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from rocloud.config import REPO_ROOT, load_config, validate
from rocloud.pipeline import run_storm
from rocloud.tracks import read_tracks

REG = REPO_ROOT / "tests" / "data" / "regression"
DEFAULT_TRACKS = [(REG / "alex2010_pa21_block.dat", "kmh"),
                  (REG / "john2024_input.dat", "ms")]
VARIABLES = ["r_out_km", "r_ne", "r_nw", "r_sw", "r_se", "r_mean",
             "asymmetry", "dispersion", "solidity", "n_quadrants"]
CHANGE_TOL = 0.005  # results are rounded to 0.01


def set_dotted(cfg: dict, dotted: str, value) -> dict:
    out = copy.deepcopy(cfg)
    node = out
    *parents, last = dotted.split(".")
    for key in parents:
        node = node.setdefault(key, {})
    node[last] = value
    return out


def parse_change(text: str):
    key, _, value = text.partition("=")
    if not key or not _:
        raise argparse.ArgumentTypeError(f"expected KEY=VALUE, got {text!r}")
    return key.strip(), yaml.safe_load(value)


def run_all(tracks_list, cfg, workers):
    frames = []
    for tracks in tracks_list:
        for _, storm in tracks.groupby("storm_id", sort=False):
            result, _ = run_storm(storm, cfg, workers=workers)
            frames.append(result)
    return pd.concat(frames, ignore_index=True)


def effect(base: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for var in VARIABLES:
        a, b = base[var].to_numpy(float), new[var].to_numpy(float)
        both = ~np.isnan(a) & ~np.isnan(b)
        d = b[both] - a[both]
        rows.append({
            "variable": var,
            "fixes": int(both.sum()),
            "mean_diff": float(d.mean()) if d.size else np.nan,
            "mean_abs_diff": float(np.abs(d).mean()) if d.size else np.nan,
            "max_abs_diff": float(np.abs(d).max()) if d.size else np.nan,
            "pct_changed": 100 * float((np.abs(d) > CHANGE_TOL).mean()) if d.size
            else np.nan,
            "missing_changed": int((np.isnan(a) != np.isnan(b)).sum()),
        })
    return pd.DataFrame(rows)


def markdown(table: pd.DataFrame) -> str:
    """Markdown table without extra dependencies (``tabulate``)."""
    def cell(x):
        return f"{x:.3f}" if isinstance(x, float) else str(x)
    head = "| " + " | ".join(table.columns) + " |"
    rule = "|" + "|".join("---" for _ in table.columns) + "|"
    body = ["| " + " | ".join(cell(x) for x in row) + " |"
            for row in table.itertuples(index=False)]
    return "\n".join([head, rule, *body])


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", type=Path,
                        default=REPO_ROOT / "configs/experiments/legacy_v23.yaml")
    parser.add_argument("--change", type=parse_change, action="append",
                        required=True, help="KEY=VALUE, repeatable")
    parser.add_argument("--set", type=parse_change, action="append", default=[],
                        help="KEY=VALUE applied to the base and every scenario")
    parser.add_argument("--cumulative", action="store_true",
                        help="apply the changes one after another")
    parser.add_argument("--tracks", type=Path, nargs="+")
    parser.add_argument("--storms", nargs="+",
                        help="storm identifiers to keep (e.g. from an IBTrACS file)")
    parser.add_argument("--mws-unit", default="kmh")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--out", type=Path, default=Path("outputs/diagnostics"))
    args = parser.parse_args()

    base_cfg = load_config(args.base)
    for key, value in args.set:
        base_cfg = set_dotted(base_cfg, key, value)
    validate(base_cfg)
    pairs = ([(p, args.mws_unit) for p in args.tracks] if args.tracks
             else DEFAULT_TRACKS)
    tracks_list = [read_tracks(p, mws_unit=u) for p, u in pairs]
    if args.storms:
        tracks_list = [t[t["storm_id"].isin(args.storms)] for t in tracks_list]
        tracks_list = [t for t in tracks_list if len(t)]

    scenarios, cfg = [], base_cfg
    for key, value in args.change:
        start = cfg if args.cumulative else base_cfg
        cfg = set_dotted(start, key, value)
        validate(cfg)
        label = ("+ " if args.cumulative else "") + f"{key}={value}"
        scenarios.append((label, cfg))

    print(f"base: {args.base.name}"
          + (" + " + ", ".join(f"{k}={v}" for k, v in args.set) if args.set else "")
          + ", storms: "
          f"{', '.join(t['storm_id'].iloc[0] for t in tracks_list)}", flush=True)
    base = run_all(tracks_list, base_cfg, args.workers)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    args.out.mkdir(parents=True, exist_ok=True)
    report, per_fix, previous = [], [], base
    for label, cfg in scenarios:
        print(f"running {label} ...", flush=True)
        new = run_all(tracks_list, cfg, args.workers)
        ref = previous if args.cumulative else base
        report.append(f"### {label}\n\n" + markdown(effect(ref, new)))
        diff = new[["storm_id", "time"] + VARIABLES].copy()
        diff[VARIABLES] = new[VARIABLES].to_numpy(float) - ref[VARIABLES].to_numpy(
            float)
        diff.insert(0, "scenario", label)
        per_fix.append(diff)
        previous = new
    if args.cumulative and len(scenarios) > 1:
        report.append("### all changes vs base\n\n" + markdown(effect(base, new)))

    sets = ", ".join(f"`{k}={v}`" for k, v in args.set)
    text = (f"# Effect of configuration changes ({stamp})\n\nBase: `{args.base}`"
            + (f" with {sets}" if sets else "") + "\n\n")
    text += "\n\n".join(report) + "\n"
    print("\n" + text)
    (args.out / f"impact_{stamp}.md").write_text(text)
    pd.concat(per_fix).to_csv(args.out / f"impact_{stamp}_per_fix.csv", index=False)
    print(f"saved to {args.out}/impact_{stamp}.*")


if __name__ == "__main__":
    main()
