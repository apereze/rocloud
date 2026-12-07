"""Count the invalid cloud polygons that ROCLOUD meets in each fix (V4).

For every fix it reports how many contour polygons touch the search circle,
how many of those are invalid (self-touching contours of clouds joined through
a corner pixel), and whether the ITCZ cut applies to that fix. In 2.3 an invalid
polygon is repaired with ``buffer(0)`` only when the cut applies; otherwise it
is measured as traced.

Example (repository root, environment ``rocloud``):
    python scripts/count_invalid_polygons.py \\
        --set ir.grid=file --set itcz.lat_max_deg=10.0

``--set KEY=VALUE`` modifies ``legacy_v23`` as in ``compare_configs.py``.
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd
import shapely
import yaml

from rocloud.config import REPO_ROOT, load_config, validate
from rocloud.mergir import ir_image
from rocloud.segmentation import cloud_polygons
from rocloud.tracks import read_tracks

REG = REPO_ROOT / "tests" / "data" / "regression"
TRACKS = [(REG / "alex2010_pa21_block.dat", "kmh"),
          (REG / "john2024_input.dat", "ms")]


def set_dotted(cfg: dict, dotted: str, value) -> None:
    node = cfg
    *parents, last = dotted.split(".")
    for key in parents:
        node = node.setdefault(key, {})
    node[last] = value


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--set", action="append", default=[], help="KEY=VALUE")
    args = parser.parse_args()
    cfg = load_config(REPO_ROOT / "configs/experiments/legacy_v23.yaml")
    for item in args.set:
        key, _, value = item.partition("=")
        set_dotted(cfg, key.strip(), yaml.safe_load(value))
    validate(cfg)

    rows = []
    for path, unit in TRACKS:
        tracks = read_tracks(path, mws_unit=unit).reset_index(drop=True)
        for i, fix in tracks.iterrows():
            _, st = cloud_polygons(ir_image(fix["time"], cfg), fix["lon"], fix["lat"],
                                   fix["r_out_km"], cfg, return_stages=True)
            touching = np.asarray(st.get("touching", []), dtype=object)
            rows.append({"storm_id": fix["storm_id"], "fix": i,
                         "touching": len(touching),
                         "invalid": int((~shapely.is_valid(touching)).sum())
                         if len(touching) else 0,
                         "itcz_cut": st.get("itcz_mask") is not None})
    table = pd.DataFrame(rows)
    bad = table[table["invalid"] > 0]
    print(bad.to_string(index=False) if len(bad) else "no invalid polygons")
    print()
    summary = table.groupby("storm_id").agg(
        fixes=("fix", "size"), touching=("touching", "sum"),
        invalid=("invalid", "sum"),
        fixes_with_invalid=("invalid", lambda x: int((x > 0).sum())))
    summary["invalid_not_repaired"] = bad[~bad["itcz_cut"]].groupby(
        "storm_id")["invalid"].sum()
    print(summary.fillna(0).astype(int).to_string())


if __name__ == "__main__":
    main()
