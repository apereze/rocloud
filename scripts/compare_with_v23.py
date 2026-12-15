"""Compare a version 3 database with the published 2.3 database, storm by storm.

Both files are read with ``rocloud.io.read_database`` and paired by storm and
fix time. For each storm it reports the fixes in both, only in v3 and only in
2.3, the mean and mean absolute difference (v3 - 2.3) of the radii and the
metrics, and the fixes with the largest change of Rp, to be explained with
``scripts/explain_fix_change.py`` or ``scripts/plot_fix.py``.

Example (repository root, environment ``rocloud``):
    python scripts/compare_with_v23.py \\
        --v3 outputs/v3_test/NA_TCSize_2010_2010.dat \\
        --v23 ../mendeley_v1/NA_TCSize_2000_2020.dat --storms AL012010
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from rocloud.io import read_database

COLUMNS = ["r_ne", "r_nw", "r_sw", "r_se", "r_mean", "asymmetry", "dispersion",
           "solidity", "rpb_ne", "rpb_nw", "rpb_sw", "rpb_se", "rpb_mean"]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--v3", nargs="+", type=Path, required=True)
    parser.add_argument("--v23", nargs="+", type=Path, required=True)
    parser.add_argument("--storms", nargs="*", help="storm identifiers (default: all)")
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--out", type=Path, default=Path("outputs/diagnostics"))
    args = parser.parse_args()

    v3 = pd.concat([read_database(p) for p in args.v3], ignore_index=True)
    v23 = pd.concat([read_database(p) for p in args.v23], ignore_index=True)
    if args.storms:
        v3, v23 = (t[t["storm_id"].isin(args.storms)] for t in (v3, v23))
    v23 = v23[v23["storm_id"].isin(v3["storm_id"].unique())]
    both = v3.merge(v23, on=["storm_id", "time"], how="outer",
                    suffixes=("_v3", "_v23"), indicator=True)

    rows = []
    for storm, g in both.groupby("storm_id"):
        common = g[g["_merge"] == "both"]
        row = {"storm": storm, "both": len(common),
               "only_v3": int((g["_merge"] == "left_only").sum()),
               "only_v23": int((g["_merge"] == "right_only").sum()),
               "v3_without_radii": int(g.loc[g["_merge"] != "right_only",
                                             "r_mean_v3"].isna().sum())}
        for c in COLUMNS:
            d = common[f"{c}_v3"] - common[f"{c}_v23"]
            row[f"d_{c}"] = d.mean()
            row[f"abs_d_{c}"] = d.abs().mean()
        rows.append(row)
    table = pd.DataFrame(rows)
    pd.set_option("display.width", 200)
    print(table[["storm", "both", "only_v3", "only_v23", "v3_without_radii"]]
          .to_string(index=False))
    print()
    diffs = ["storm"] + [f"{p}{c}" for c in COLUMNS for p in ("d_", "abs_d_")]
    print(table[diffs].set_index("storm").round(2).T.to_string())

    common = both[both["_merge"] == "both"].copy()
    common["d_r_mean"] = common["r_mean_v3"] - common["r_mean_v23"]
    print(f"\nlargest |dRp| (top {args.top} per storm):")
    for _, g in common.groupby("storm_id"):
        top = g.reindex(g["d_r_mean"].abs().sort_values(ascending=False).index)
        print(top.head(args.top)[["storm_id", "time", "lat_v3", "lon_v3", "r_mean_v23",
                                  "r_mean_v3", "d_r_mean"]]
              .to_string(index=False, float_format="%.2f"))

    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / "compare_with_v23.csv"
    both.drop(columns="_merge").assign(source=both["_merge"].astype(str)).to_csv(
        path, index=False)
    print(f"\nsaved to {path}")


if __name__ == "__main__":
    main()
