"""Quality control of a ROCLOUD run (``rocloud run`` with the database format).

Reads ``rocloud_fixes.csv`` (every column of every fix) from the run folder and
reports, per basin:

- fixes and storms, fixes with radii, failed fixes (``error``) and fixes without
  radii for other reasons (no r_out, north of the cut, no clouds);
- quadrants filled with the wind-profile radius (``W`` in ``radius_source``) and
  fixes whose clouds reach the edge of the IR window (``n_edge_clouds`` > 0:
  radius possibly underestimated);
- distributions of r_out, Rp, A, D and S, and values outside their range
  (S > 1, D > 1, A < 0);
- quadrants from the wind profile by intensity (TD < 17.5 m/s <= TS < 33 m/s <= H);
- RPB: fixes that can have one (radii, from rpb.first_date), fixes with RPB,
  RPB errors, distribution of the RPB mean and of RPB / Rp.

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
RPB_FIRST = pd.Timestamp("2000-06-01")          # IMERG V07 Final (rpb.first_date)


def as_text(col: pd.Series) -> pd.Series:
    """Error columns: empty cells are read as NaN (float); compare as text."""
    return col.astype("string").fillna("")


def basin(storm_id: str) -> str:
    return {"AL": "NA", "EP": "EP", "CP": "EP"}.get(storm_id[:2], "other")


def summary(df: pd.DataFrame) -> list[str]:
    out = []
    has_radii = df["r_mean"].notna()
    failed = as_text(df["error"]) != ""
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

    # quadrants filled with r_out, by intensity
    cls = pd.cut(df["vmax_ms"], [-1, 17.5, 33, 1e3], right=False, labels=["TD", "TS", "H"])
    by = pd.DataFrame({"fixes": has_radii, ">=1 W": (filled > 0) & has_radii,
                       "4 W": (filled == 4) & has_radii}).groupby(cls, observed=False).sum()
    by["% >=1 W"] = (100 * by[">=1 W"] / by["fixes"].clip(lower=1)).round(1)
    out.append("wind-profile quadrants by intensity:\n" + by.to_string())

    # RPB
    if "rpb_mean" in df:
        can = has_radii & (df["time"] >= RPB_FIRST)
        rpb = df["rpb_mean"].where(df["rpb_mean"] > -9000)
        has = can & rpb.notna()
        err = can & (as_text(df.get("rpb_error", pd.Series("", index=df.index))) != "")
        out.append(f"RPB: can have one {int(can.sum())}, with RPB {int(has.sum())}, "
                   f"errors {int(err.sum())}, no rain band {int((can & ~has & ~err).sum())}")
        if has.any():
            ratio = rpb[has] / df.loc[has, "r_mean"]
            out.append(pd.DataFrame({"rpb_mean": rpb[has], "rpb/r_mean": ratio}).describe(
                percentiles=[0.05, 0.25, 0.5, 0.75, 0.95]).round(2).to_string())
            out.append(f"RPB > Rp in {100 * (ratio > 1).mean():.1f} % of the fixes; "
                       f"RPB > 1.5 Rp in {100 * (ratio > 1.5).mean():.1f} %")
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
    df[as_text(df["error"]) != ""][cols].to_csv(args.run / "qc_failed.csv",
                                                  index=False)
    edge = df[df["n_edge_clouds"].fillna(0) > 0]
    edge[cols[:-1] + ["r_mean", "n_edge_clouds"]].to_csv(args.run / "qc_edge.csv",
                                                         index=False)
    print(f"written: {args.run / 'qc_summary.txt'}, qc_failed.csv, qc_edge.csv")


if __name__ == "__main__":
    main()
