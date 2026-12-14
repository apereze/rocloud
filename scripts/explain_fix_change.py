"""Explain why a configuration change moves the results of one fix.

Runs the cloud segmentation of one fix with the base configuration and with
the changes, keeping every intermediate stage (contour polygons, polygons that
touch the search circle, after the ITCZ cut, final polygons with area), and
lists the clouds that enter or leave the result with the threshold responsible:

- ``area``: the cloud exists in both, but its area crosses ``min_area_km2``;
- ``inside rule``: it fails the v3 rule (share or area inside the search
  circle, or covering the centre) in one run only;
- ``circle``: it touches the search circle in one configuration only;
- ``itcz``: it is removed by the ITCZ cut in one configuration only;
- ``mask``: its contour exists in one configuration only.

It also shows, for each quadrant and run, the cloud and the vertex that set the
radius and how far that vertex is from the quadrant boundaries (the meridian and
parallel of the centre): a radius that jumps while no cloud enters or leaves is
a vertex that crossed one of those lines.

``--set`` applies a change to both runs, to isolate one step of a sequence.

Example (repository root, environment ``rocloud``):
    python scripts/explain_fix_change.py \\
        tests/data/regression/alex2010_pa21_block.dat 1 --change ir.grid=file
    python scripts/explain_fix_change.py \\
        tests/data/regression/alex2010_pa21_block.dat 24 --set ir.grid=file \\
        --set distance.method=geodesic --change search.circle=geodesic
"""

from __future__ import annotations

import argparse
import copy

import numpy as np
import shapely
import yaml

from rocloud import mergir, segmentation
from rocloud.config import REPO_ROOT, load_config, validate
from rocloud.radii import QUADRANTS, distances_km, quadrant_masks, quadrant_radii
from rocloud.tracks import read_tracks
from rocloud.wind_profile import apply_outer_radius


def set_dotted(cfg, dotted, value):
    out = copy.deepcopy(cfg)
    node = out
    *parents, last = dotted.split(".")
    for key in parents:
        node = node.setdefault(key, {})
    node[last] = value
    return out


def stages(tb, fix, cfg):
    """Intermediate polygons of ``segmentation.cloud_polygons`` for one fix."""
    clouds, st = segmentation.cloud_polygons(tb, fix.lon, fix.lat, fix.r_out_km, cfg,
                                             return_stages=True)
    empty = np.array([], dtype=object)
    for key in ("contours", "touching", "parts"):
        st.setdefault(key, empty)
    for key in ("area", "inside_area_km2", "inside_fraction"):
        st.setdefault(key, np.array([]))
    st.setdefault("contains_center", np.array([], dtype=bool))
    st.setdefault("kept", np.array([], dtype=bool))
    st["final"] = np.asarray(clouds.geometry, dtype=object)
    st["final_area"] = clouds["area_km2"].to_numpy()
    st["final_fraction"] = clouds["inside_fraction"].to_numpy()
    return st


def best_match(geom, candidates):
    """Index of the candidate that overlaps ``geom`` most, or None.

    Candidates may be raw contours (invalid before the ITCZ repair), so the
    overlap is computed on repaired copies; the results are not affected.
    """
    if len(candidates) == 0:
        return None
    overlap = shapely.area(shapely.intersection(shapely.make_valid(candidates),
                                                shapely.make_valid(geom)))
    k = int(np.argmax(overlap))
    return k if overlap[k] > 0 else None


def reason(geom, other, other_cfg):
    """Threshold that keeps ``geom`` out of the other run."""
    min_area = other_cfg["segmentation"]["min_area_km2"]
    min_frac = other_cfg["search"].get("min_inside_fraction", 0.0)
    k = best_match(geom, other["parts"])
    if k is not None:
        area, frac = other["area"][k], other["inside_fraction"][k]
        if area < min_area:
            return f"area: {area:.1f} km2 there (min {min_area})"
        if not other["kept"][k]:
            return (f"inside rule: {frac:.2f} of its area and "
                    f"{other['inside_area_km2'][k]:.0f} km2 inside the circle, "
                    f"covers centre: {bool(other['contains_center'][k])} "
                    f"(min fraction {min_frac})")
        return f"split or merged differently there ({area:.1f} km2, {frac:.2f} inside)"
    if best_match(geom, other["touching"]) is not None:
        return "itcz: removed by the ITCZ cut there"
    if best_match(geom, other["contours"]) is not None:
        gap = shapely.distance(shapely.make_valid(
            other["contours"][best_match(geom, other["contours"])]), other["circle"])
        return f"circle: does not touch the search circle there (gap {gap:.4f} deg)"
    return "mask: no matching contour there"


def farthest(final, fix, cfg):
    """Per quadrant: radius, cloud index and the vertex that sets it."""
    out = {}
    for j, geom in enumerate(final):
        xy = shapely.get_coordinates(
            shapely.get_exterior_ring(shapely.get_parts(geom)))
        x, y = xy[:, 0], xy[:, 1]
        d = distances_km(fix.lon, fix.lat, x, y, cfg)
        for q, m in quadrant_masks(x, y, fix.lon, fix.lat, cfg).items():
            if m.any():
                i = np.flatnonzero(m)[np.argmax(d[m])]
                if d[i] > out.get(q, (0.0,))[0]:
                    edge = min(abs(y[i] - fix.lat) * 111.2,
                               abs(x[i] - fix.lon) * 111.2 * np.cos(np.radians(y[i])))
                    out[q] = (d[i], j, y[i], x[i], edge)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tracks")
    parser.add_argument("fix", type=int, help="row of the fix within its storm")
    parser.add_argument("--storm", help="storm id, if the file has several")
    parser.add_argument("--mws-unit", default="kmh")
    parser.add_argument("--base", default=str(REPO_ROOT / "configs/experiments/"
                                               "legacy_v23.yaml"))
    parser.add_argument("--change", action="append", required=True,
                        help="KEY=VALUE applied to the new run only")
    parser.add_argument("--set", action="append", default=[],
                        help="KEY=VALUE applied to both runs")
    args = parser.parse_args()

    base = load_config(args.base)
    for text in args.set:
        key, _, value = text.partition("=")
        base = set_dotted(base, key, yaml.safe_load(value))
    validate(base)
    new = base
    for text in args.change:
        key, _, value = text.partition("=")
        new = set_dotted(new, key, yaml.safe_load(value))
    validate(new)

    tracks = read_tracks(args.tracks, mws_unit=args.mws_unit)
    if args.storm:
        tracks = tracks[tracks["storm_id"] == args.storm]
    fix = tracks.reset_index(drop=True).iloc[args.fix]
    print(f"{fix.storm_id} fix {args.fix}: {fix.time} lat={fix.lat} lon={fix.lon} "
          f"r_out={fix.r_out_km} km; set: {', '.join(args.set) or '-'}; "
          f"change: {', '.join(args.change)}")

    runs = {}
    for label, cfg in (("base", base), ("new", new)):
        # r_out as the configuration computes it (outer_radius.source)
        f = apply_outer_radius(tracks.reset_index(drop=True), cfg).iloc[args.fix]
        runs[label] = stages(mergir.ir_image(f.time, cfg, f.lon, f.lat, f.r_out_km),
                             f, cfg)
        r = quadrant_radii(runs[label]["final"], fix.lon, fix.lat, cfg)
        print(f"  {label}: {len(runs[label]['final'])} clouds, radii "
              + ", ".join(f"{q}={v:.2f}" for q, v in zip(QUADRANTS, r, strict=True)))

    cfgs = {"base": base, "new": new}
    for this, other in (("new", "base"), ("base", "new")):
        for j, geom in enumerate(runs[this]["final"]):
            if best_match(geom, runs[other]["final"]) is None:
                c = shapely.centroid(geom)
                print(f"  only in {this}: cloud {j}, {runs[this]['final_area'][j]:.1f} "
                      f"km2, {runs[this]['final_fraction'][j]:.2f} inside, at "
                      f"({c.y:.2f}, {c.x:.2f}) -> "
                      + reason(geom, runs[other], cfgs[other]))

    far = {label: farthest(runs[label]["final"], fix, cfgs[label]) for label in runs}
    print("  quadrant  run   radius_km  cloud  vertex (lat, lon)   km to boundary")
    for q in QUADRANTS:
        for label in ("base", "new"):
            if q in far[label]:
                d, j, y, x, edge = far[label][q]
                print(f"  {q:8s}  {label:4s}  {d:9.1f}  {j:5d}  ({y:6.2f}, {x:7.2f})"
                      f"  {edge:6.1f}")


if __name__ == "__main__":
    main()
