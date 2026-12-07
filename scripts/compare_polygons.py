"""Compare the cloud polygons of one fix: ROCLOUD 2.3 (reference) vs rocloud.

Pairs every polygon of 2.3 with the new polygon that overlaps it most and
reports areas, vertices, Hausdorff distance and validity, plus the four
quadrant radii computed the 2.3 way (farthest exterior vertex per quadrant box,
planar degrees x 111.1) from each set, which is what ROCLOUD actually measures.

Usage (environment ``rocloud``):
    python scripts/compare_polygons.py alex2010 28
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd
import shapely

from rocloud import itcz, mergir, segmentation
from rocloud.config import REPO_ROOT, deep_merge, load_config
from rocloud.tracks import read_pa21

REG = REPO_ROOT / "tests" / "data" / "regression"
CASES = {"alex2010": ("alex2010_input.dat", "kmh"),
         "john2024": ("john2024_input.dat", "ms")}


def quadrant_radii(geoms, lon, lat, cfg):
    """Radii of 2.3: farthest exterior vertex inside each quadrant box (km)."""
    xy = np.vstack([np.asarray(p.exterior.coords) for g in geoms
                    for p in shapely.get_parts(g)]) if len(geoms) else np.empty((0, 2))
    lon0, lon1 = cfg["quadrants"]["lon_range"]
    lat0, lat1 = cfg["quadrants"]["lat_range"]
    k = cfg["distance"]["km_per_deg_radii"]
    x, y = xy[:, 0], xy[:, 1]
    boxes = {"ne": (x >= lon) & (x <= lon1) & (y >= lat) & (y <= lat1),
             "nw": (x <= lon) & (x >= lon0) & (y >= lat) & (y <= lat1),
             "sw": (x <= lon) & (x >= lon0) & (y <= lat) & (y >= lat0),
             "se": (x >= lon) & (x <= lon1) & (y <= lat) & (y >= lat0)}
    d = np.hypot(x - lon, y - lat) * k
    return {q: round(float(d[m].max()), 2) if m.any() else 0.0
            for q, m in boxes.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("case", choices=list(CASES))
    parser.add_argument("fix", type=int)
    args = parser.parse_args()

    cfg = load_config(REPO_ROOT / "configs" / "experiments" / "legacy_v23.yaml")
    cfg = deep_merge(cfg, {"paths": {"ir_cache": str(REPO_ROOT / "data" / "interim"
                                                     / "ir_regression")},
                           "ir": {"sources": ["cache"]}})
    name, unit = CASES[args.case]
    fix = read_pa21(REG / name, mws_unit=unit).iloc[args.fix]
    tb = mergir.ir_image(fix["time"], cfg)
    new = segmentation.cloud_polygons(tb, fix["lon"], fix["lat"], fix["r_out_km"], cfg)

    ref = pd.read_csv(REG / f"legacy_polygons_{args.case}.csv.gz")
    ref = ref[ref["fix"] == args.fix]
    old_geoms = shapely.from_wkb(ref["wkb_hex"].map(bytes.fromhex).to_numpy())
    new_geoms = np.array(new.geometry)

    circle, r_deg = segmentation.search_circle(fix["lon"], fix["lat"],
                                               fix["r_out_km"], cfg)
    mask = itcz.itcz_mask(fix["lon"], fix["lat"], r_deg, circle, cfg)
    print(f"{args.case} fix {args.fix}: {fix['time']} lat={fix['lat']} "
          f"lon={fix['lon']} r_out={fix['r_out_km']} km")
    print(f"GEOS {shapely.geos_version_string}; ITCZ mask applied: {mask is not None}")
    print(f"polygons: 2.3 = {len(old_geoms)}, new = {len(new_geoms)}")

    rows = []
    for j, g_old in enumerate(old_geoms):
        overlap = shapely.area(shapely.intersection(new_geoms, g_old))
        k = int(np.argmax(overlap))
        g_new = new_geoms[k]
        a_old = float(ref["area_km2"].iloc[j])
        a_new = float(new["area_km2"].iloc[k])
        if shapely.equals_exact(shapely.normalize(g_old), shapely.normalize(g_new),
                                tolerance=1e-9):
            continue
        rows.append({
            "old": j, "new": k, "area_old": a_old, "area_new": a_new,
            "d_area_km2": a_new - a_old,
            "n_vert_old": int(shapely.get_num_coordinates(g_old)),
            "n_vert_new": int(shapely.get_num_coordinates(g_new)),
            "hausdorff_deg": float(shapely.hausdorff_distance(g_old, g_new)),
            "type_old": g_old.geom_type, "type_new": g_new.geom_type,
            "valid_old": bool(g_old.is_valid), "valid_new": bool(g_new.is_valid),
            "touches_itcz_mask": bool(mask is not None and g_new.intersects(mask)),
        })
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(pd.DataFrame(rows) if rows else "all polygons identical")

    r_old = quadrant_radii(old_geoms, fix["lon"], fix["lat"], cfg)
    r_new = quadrant_radii(new_geoms, fix["lon"], fix["lat"], cfg)
    print("quadrant radii 2.3:", r_old)
    print("quadrant radii new:", r_new)
    print("radii identical:", r_old == r_new)


if __name__ == "__main__":
    main()
