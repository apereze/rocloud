"""Figure of one fix: IR image, search circle, ITCZ mask, clouds and radii.

Draws the brightness temperature around the storm, the search circle, the area
removed as ITCZ, the clouds that count (solid), the clouds that touch the circle
but are left out (dashed: area, inside fraction or ITCZ), the meridian and
parallel of the centre (quadrant boundaries) and a segment from the centre to the
vertex that sets each quadrant radius. With ``--change`` it draws a second panel
with the changed configuration, on the same map.

Examples (repository root, environment ``rocloud``):
    python scripts/plot_fix.py tests/data/regression/alex2010_pa21_block.dat 24
    python scripts/plot_fix.py tests/data/regression/john2024_input.dat 22 \\
        --mws-unit ms --set ir.grid=file --set distance.method=geodesic \\
        --set search.circle=geodesic --change search.min_inside_fraction=0.25

Figures go to ``outputs/figures/fix_<storm>_<fix>.png``.
"""

from __future__ import annotations

import argparse
import copy
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import shapely  # noqa: E402
import yaml  # noqa: E402

from rocloud import mergir, segmentation  # noqa: E402
from rocloud.config import REPO_ROOT, load_config, validate  # noqa: E402
from rocloud.radii import QUADRANTS, distances_km, quadrant_masks  # noqa: E402
from rocloud.tracks import read_tracks  # noqa: E402
from rocloud.wind_profile import apply_outer_radius  # noqa: E402

try:  # coastlines if cartopy and its Natural Earth data are available
    import cartopy.crs as ccrs
except ImportError:  # pragma: no cover
    ccrs = None

COLORS = {"ne": "tab:red", "nw": "tab:green", "sw": "tab:purple", "se": "tab:orange"}


def set_dotted(cfg, dotted, value):
    out = copy.deepcopy(cfg)
    node = out
    *parents, last = dotted.split(".")
    for key in parents:
        node = node.setdefault(key, {})
    node[last] = value
    return out


def apply(cfg, changes):
    for text in changes:
        key, _, value = text.partition("=")
        cfg = set_dotted(cfg, key, yaml.safe_load(value))
    validate(cfg)
    return cfg


def outline(ax, geom, kw, transform):
    for part in shapely.get_parts(geom):
        if part.is_empty or part.geom_type != "Polygon":
            continue
        x, y = np.asarray(part.exterior.coords).T
        ax.plot(x, y, **kw, **transform)


def farthest_vertices(final, fix, cfg):
    """Per quadrant: (distance, lon, lat) of the vertex that sets the radius."""
    out = {}
    for geom in final:
        for part in shapely.get_parts(geom):
            xy = np.asarray(part.exterior.coords)
            d = distances_km(fix.lon, fix.lat, xy[:, 0], xy[:, 1], cfg)
            masks = quadrant_masks(xy[:, 0], xy[:, 1], fix.lon, fix.lat, cfg)
            for q, m in masks.items():
                if m.any():
                    i = np.flatnonzero(m)[np.argmax(d[m])]
                    if d[i] > out.get(q, (0.0,))[0]:
                        out[q] = (d[i], xy[i, 0], xy[i, 1])
    return out


def panel(ax, tb, fix, cfg, label, box, transform):
    clouds, st = segmentation.cloud_polygons(tb, fix.lon, fix.lat, fix.r_out_km,
                                             cfg, return_stages=True)
    lon0, lon1, lat0, lat1 = box
    sub = tb.sel(lon=slice(lon0, lon1), lat=slice(lat0, lat1))
    ax.imshow(sub.values, origin="lower", cmap="Greys", vmin=190, vmax=300,
              extent=(float(sub.lon[0]), float(sub.lon[-1]), float(sub.lat[0]),
                      float(sub.lat[-1])), interpolation="nearest", **transform)
    if st.get("itcz_mask") is not None:
        outline(ax, st["itcz_mask"], {"color": "magenta", "lw": 1.0, "ls": ":"},
                transform)
    outline(ax, st["circle"], {"color": "black", "lw": 1.2, "ls": "--"}, transform)
    final = np.asarray(clouds.geometry, dtype=object)
    for geom, is_kept in zip(st.get("parts", []), st.get("kept", []), strict=True):
        outline(ax, geom, {"color": "deepskyblue" if is_kept else "orange",
                           "lw": 1.0, "ls": "-" if is_kept else "--"}, transform)
    ax.axhline(fix.lat, color="white", lw=0.6, ls=":")
    ax.axvline(fix.lon, color="white", lw=0.6, ls=":")
    radii = []
    for q, (d, x, y) in farthest_vertices(final, fix, cfg).items():
        ax.plot([fix.lon, x], [fix.lat, y], color=COLORS[q], lw=1.6, **transform)
        radii.append(f"{q} {d:.0f}")
    ax.plot(fix.lon, fix.lat, "r+", ms=10, mew=2, **transform)
    if ccrs:
        ax.set_extent(box, crs=ccrs.PlateCarree())
    else:
        ax.set_xlim(lon0, lon1)
        ax.set_ylim(lat0, lat1)
    radii_text = ", ".join(sorted(radii, key=lambda t: QUADRANTS.index(t.split()[0])))
    ax.set_title(textwrap.fill(label, 70)
                 + f"\n{len(final)} clouds; radii km: {radii_text}", fontsize=9)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tracks")
    parser.add_argument("fix", type=int)
    parser.add_argument("--storm")
    parser.add_argument("--mws-unit", default="kmh")
    parser.add_argument("--base", default=str(REPO_ROOT / "configs/experiments/"
                                               "legacy_v23.yaml"))
    parser.add_argument("--set", action="append", default=[],
                        help="KEY=VALUE applied to both panels")
    parser.add_argument("--change", action="append", default=[],
                        help="KEY=VALUE for a second panel")
    parser.add_argument("--margin", type=float, default=1.5, help="degrees")
    parser.add_argument("--out", type=Path, default=Path("outputs/figures"))
    parser.add_argument("--no-coast", action="store_true",
                        help="skip coastlines (first use downloads Natural Earth)")
    args = parser.parse_args()
    global ccrs
    if args.no_coast:
        ccrs = None

    base = apply(load_config(args.base), args.set)
    cfgs = [("base" + (": " + ", ".join(args.set) if args.set else ""), base)]
    if args.change:
        cfgs.append(("change: " + ", ".join(args.change), apply(base, args.change)))

    tracks = read_tracks(args.tracks, mws_unit=args.mws_unit)
    if args.storm:
        tracks = tracks[tracks["storm_id"] == args.storm]
    fix = tracks.reset_index(drop=True).iloc[args.fix]

    # one map for all panels: the search circle plus every cloud that touches it
    def fix_of(cfg):  # r_out as the configuration computes it
        return apply_outer_radius(tracks.reset_index(drop=True), cfg).iloc[args.fix]

    def image(cfg):
        f = fix_of(cfg)
        return mergir.ir_image(f.time, cfg, f.lon, f.lat, f.r_out_km)

    bounds = []
    for _, cfg in cfgs:
        _, st = segmentation.cloud_polygons(image(cfg), fix.lon, fix.lat,
                                            fix_of(cfg).r_out_km, cfg,
                                            return_stages=True)
        bounds.append(st["circle"].bounds)
        if len(st.get("parts", [])):
            bounds.append(shapely.total_bounds(st["parts"]))
    b = np.array(bounds)
    box = (b[:, 0].min() - args.margin, b[:, 2].max() + args.margin,
           max(b[:, 1].min() - args.margin, -59.9),
           min(b[:, 3].max() + args.margin, 59.9))

    kw = {"subplot_kw": {"projection": ccrs.PlateCarree()}} if ccrs else {}
    fig, axes = plt.subplots(1, len(cfgs), figsize=(7 * len(cfgs), 6.5), squeeze=False,
                             **kw)
    transform = {"transform": ccrs.PlateCarree()} if ccrs else {}
    for ax, (label, cfg) in zip(axes[0], cfgs, strict=True):
        panel(ax, image(cfg), fix_of(cfg), cfg, label, box, transform)
        if ccrs:
            ax.coastlines("50m", color="yellow", lw=0.6)
            ax.gridlines(draw_labels=True, lw=0.3, alpha=0.5)
    fig.suptitle(f"{fix.storm_id} {fix.storm_name} fix {args.fix}: "
                 f"{fix.time:%Y-%m-%d %H%M} UTC, {fix.lat}°, {fix.lon}°, "
                 f"r_out = {fix.r_out_km:.0f} km\n"
                 "solid blue: clouds that count; dashed orange: touch the circle but "
                 "left out; dotted magenta: ITCZ area", fontsize=10)
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"fix_{fix.storm_id}_{args.fix}.png"
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(path, dpi=130, bbox_inches="tight")
    print(f"figure -> {path}")


if __name__ == "__main__":
    main()
