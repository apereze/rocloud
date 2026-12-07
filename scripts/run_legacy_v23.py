"""Run the unmodified ROCLOUD 2.3 on the regression cases and compare.

Loads the function definitions of ``legacy/ROCLoud_V2.3.py`` (everything above
its interactive main block) without editing the file; the only change, made in
memory, is the folder of the IR images. Each case follows the main block of
2.3: data_lec -> cal_pol -> calculo_radios -> radio_prom -> assym -> disp -> soli.

Results are compared with the frozen references in ``tests/data/regression``:
same missing pattern, radii and Rp within ``--tol-km`` in at least 95 % of the
fixes, A, D and S within ``--tol-shape``.

Runs in the ``rocloud-legacy`` environment (Python 3.9):
    python scripts/run_legacy_v23.py --cache data/interim/ir_regression
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

LEGACY = Path("legacy/ROCLoud_V2.3.py")
REG = Path("tests/data/regression")
OUT = ["rne", "rnw", "rsw", "rse", "Rp", "A", "D", "S"]
RADII = ["rne", "rnw", "rsw", "rse", "Rp"]
SHAPE = ["A", "D", "S"]
CASES = {
    "alex2010": {
        "input": "alex2010_input.dat",
        "ref": "alex2010_v23.dat",
        "sep": "\t",
        "names": ["date", "time", "lat", "lon", "MWS", "CPSL"] + OUT,
    },
    "john2024": {
        "input": "john2024_input.dat",
        "ref": "john2024_v23.dat",
        "sep": ",",
        "names": ["dd", "mm", "yy", "hh", "lat", "lon", "R34", "R"] + OUT,
    },
}


def load_legacy(cache):
    """Execute the definitions of ROCLOUD 2.3 with the IR folder redirected."""
    src = LEGACY.read_text(encoding="utf-8")
    head, found, _ = src.partition('cuenca = input(')
    if not found:
        raise RuntimeError("main block of ROCLOUD 2.3 not found")
    old = "filename='D:/IR/merg_'"
    if head.count(old) != 1:
        raise RuntimeError("IR path of ROCLOUD 2.3 not found exactly once")
    head = head.replace(old, "filename='" + str(cache.resolve()) + "/merg_'")
    # known, harmless warnings of geopandas 0.10 inside 2.3 (behaviour unchanged)
    for message in (r"Currently, index_parts defaults to True",
                    r"Geometry is in a geographic CRS",
                    r"`keep_geom_type=True` in overlay"):
        warnings.filterwarnings("ignore", message=message)
    namespace = {"__name__": "rocloud_legacy_v23"}
    exec(compile(head, str(LEGACY), "exec"), namespace)
    return namespace


def run_case(ns, input_name):
    """Main block of ROCLOUD 2.3 for one storm, without writing files."""
    with contextlib.redirect_stdout(io.StringIO()):  # 2.3 prints every fix index
        data = ns["data_lec"](str(REG), input_name)
        poly = ns["cal_pol"](data)
        data["rne"], data["rnw"], data["rsw"], data["rse"] = ns["calculo_radios"](
            data, poly)
        data["Rp"] = np.round(ns["radio_prom"](data), 2)
        data["A"] = ns["assym"](data)
        data["D"] = ns["disp"](data, poly)
        data["S"] = ns["soli"](data, poly)
    return data.fillna(-9999)


def compare(case, new, tol_km, tol_shape):
    """Fix-by-fix comparison with the frozen reference."""
    cfg = CASES[case]
    ref = pd.read_csv(REG / cfg["ref"], sep=cfg["sep"], header=None,
                      names=cfg["names"])
    table = pd.DataFrame({"fix": np.arange(len(ref))})
    for col in OUT:
        r = ref[col].astype(float).to_numpy()
        n = new[col].astype(float).to_numpy()
        table[col + "_ref"], table[col + "_new"] = r, n
        table[col + "_diff"] = np.where((r == -9999) | (n == -9999), np.nan, n - r)
        table[col + "_miss_ok"] = (r == -9999) == (n == -9999)
    miss_ok = bool(table[[c + "_miss_ok" for c in OUT]].all().all())
    radii_max = table[[c + "_diff" for c in RADII]].abs().max(axis=1)
    shape_max = table[[c + "_diff" for c in SHAPE]].abs().max(axis=1)
    frac_radii = float((radii_max.fillna(0) <= tol_km).mean())
    shape_ok = bool((shape_max.fillna(0) <= tol_shape + 1e-9).all())
    summary = {
        "fixes": len(ref),
        "missing_pattern_equal": miss_ok,
        "fixes_identical": int(((radii_max.fillna(0) == 0)
                                & (shape_max.fillna(0) == 0)).sum()),
        "radii_max_abs_diff_km": float(radii_max.max()),
        "radii_fraction_within_tol": frac_radii,
        "shape_max_abs_diff": float(shape_max.max()),
        "passed": bool(miss_ok and frac_radii >= 0.95 and shape_ok),
    }
    return table, summary


def versions():
    import cv2
    import geopandas
    import pyproj
    import shapely

    geos = getattr(shapely, "geos_version_string", None)
    if geos is None:
        from shapely import geos as _geos
        geos = _geos.geos_version_string
    return {"python": sys.version.split()[0], "numpy": np.__version__,
            "pandas": pd.__version__, "geopandas": geopandas.__version__,
            "shapely": shapely.__version__, "geos": geos,
            "pyproj": pyproj.__version__, "opencv": cv2.__version__}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cache", type=Path,
                        default=Path("data/interim/ir_regression"))
    parser.add_argument("--cases", nargs="+", default=list(CASES),
                        choices=list(CASES))
    parser.add_argument("--tol-km", type=float, default=4.0)
    parser.add_argument("--tol-shape", type=float, default=0.01)
    parser.add_argument("--out", type=Path, default=Path("outputs/diagnostics"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    ns = load_legacy(args.cache)
    report = {"versions": versions(), "tol_km": args.tol_km,
              "tol_shape": args.tol_shape, "cases": {}}
    for case in args.cases:
        print(f"Running ROCLOUD 2.3 on {case} ...", flush=True)
        new = run_case(ns, CASES[case]["input"])
        table, summary = compare(case, new, args.tol_km, args.tol_shape)
        table.to_csv(args.out / f"legacy_v23_{case}.csv", index=False)
        report["cases"][case] = summary
        print(json.dumps(summary, indent=2), flush=True)

    (args.out / "legacy_v23_summary.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report["versions"], indent=2))
    ok = all(s["passed"] for s in report["cases"].values())
    print("\nREGRESSION STEP 3:", "PASSED" if ok else "FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
