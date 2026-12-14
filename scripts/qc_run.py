"""Quality control of a ROCLOUD run (``rocloud run`` with the database format).

Reads ``rocloud_fixes.csv`` (every column of every fix) from the run folder and
reports, per basin:

- fixes and storms, fixes with radii, failed fixes (``error``) and fixes without
  radii for other reasons (no r_out, north of the cut, no clouds);
- quadrants filled with the wind-profile radius (``W`` in ``radius_source``) and
  fixes whose clouds reach the edge of the IR window (``n_edge_clouds`` > 0:
  radius possibly underestimated);
- distributions of r_out, Rp, A, D and S, and values outside their range
  (S > 1, D > 1, A < 0).

It writes ``qc_failed.csv`` (fixes to rerun or inspect), ``qc_edge.csv`` and
``qc_summary.txt`` in the run folder.

Example (repository root, environment ``rocloud``):
    python scripts/qc_run.py outputs/v3_full
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

METRICS = ["r_out_km", "r_mean", "asymmetry", "dispersion", "solidity"]


def basin(storm_id: str) -> str:
    return {"AL": "NA", "EP": "EP", "CP": "EP"}.get(storm_id[:2], "other")


def summary(df: pd.DataFrame) -> list[str]:
    out = []
    has_radii = df["r_mean"].notna()
    failed = df["error"].fillna("") != ""
    src = df["radius_source"].fillna("----").astype(str)
    filled = src.str.count("W")
    edge = df["n_edge_clouds"].fillna(0) > 0
    out.append(f"storms {df['storm_id'].nunique()}, fixes {len(df)}, with radii "
               f"{int(has_radii.sum())} ({100 * has_radii.mean():.1f} %)")
    out.append(f"failed (error) {int(failed.sum())}; without radii and no error "
               f"{int((~has_radii & ~failed).sum())}")
    out.append(f"fixes with >= 1 quadrant from the wind profile (W) "
               f"{int((filled > 0).sum())}; all four W {int((filled == 4).sum())}")
    out.append(f"fixes with clouds at the edge of the window {int(edge.sum())} "
               f"({100 * edge[has_radii].mean():.1f} % of those with radii)")
    out.append("out of range: S > 1 {}, D > 1 {}, A < 0 {}".format(
        int((df["solidity"] > 1).sum()), int((df["dispersion"] > 1).sum()),
        int((df["asymmetry"] < 0).sum())))
    out.append(df.loc[has_radii, METRICS].describe(
        percentiles=[0.05, 0.5, 0.95]).round(2).to_string())
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run", type=Path, help="folder of the run")
    args = parser.parse_args()

    df = pd.read_csv(args.run / "rocloud_fixes.csv", parse_dates=["time"])
    df["basin"] = df["storm_id"].astype(str).map(basin)
    lines = []
    for name, g in [("ALL", df)] + list(df.groupby("basin")):
        lines += [f"=== {name}"] + summary(g) + [""]
    text = "\n".join(lines)
    print(text)
    (args.run / "qc_summary.txt").write_text(text, encoding="utf-8")

    cols = ["storm_id", "time", "lat", "lon", "vmax_ms", "r_out_km", "error"]
    df[df["error"].fillna("") != ""][cols].to_csv(args.run / "qc_failed.csv",
                                                  index=False)
    edge = df[df["n_edge_clouds"].fillna(0) > 0]
    edge[cols[:-1] + ["r_mean", "n_edge_clouds"]].to_csv(args.run / "qc_edge.csv",
                                                         index=False)
    print(f"written: {args.run / 'qc_summary.txt'}, qc_failed.csv, qc_edge.csv")


if __name__ == "__main__":
    main()
