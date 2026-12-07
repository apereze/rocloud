"""Save the cloud polygons of ROCLOUD 2.3 for the regression cases.

Runs ``cal_pol`` of the unmodified ``legacy/ROCLoud_V2.3.py`` (loaded as in
``run_legacy_v23.py``) and writes, per case, every polygon with its fix index,
geodesic area and exact geometry (hex WKB) to
``tests/data/regression/legacy_polygons_<case>.csv.gz``. These files are the
reference for ``rocloud.segmentation``.

Runs in the ``rocloud-legacy`` environment:
    python scripts/dump_legacy_polygons.py
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
from pathlib import Path

import pandas as pd
from shapely import wkb

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("run_legacy_v23",
                                              HERE / "run_legacy_v23.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def main():
    cache = Path("data/interim/ir_regression")
    ns = runner.load_legacy(cache)
    for case, cfg in runner.CASES.items():
        print(f"cal_pol of ROCLOUD 2.3 on {case} ...", flush=True)
        with contextlib.redirect_stdout(io.StringIO()):
            data = ns["data_lec"](str(runner.REG), cfg["input"])
            poly = ns["cal_pol"](data)
        table = pd.DataFrame({
            "fix": poly["ID"].astype(int).to_numpy(),
            "area_km2": poly["area"].astype(float).to_numpy(),
            "wkb_hex": [wkb.dumps(g, hex=True) for g in poly.geometry],
        })
        out = runner.REG / f"legacy_polygons_{case}.csv.gz"
        table.to_csv(out, index=False, float_format="%.17g", compression="gzip")
        print(f"  {len(table)} polygons in {table['fix'].nunique()} fixes -> {out}")


if __name__ == "__main__":
    main()
