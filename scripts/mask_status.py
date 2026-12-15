"""Progress of the stored masks and storms that can be computed offline.

For every selected storm, counts the fixes whose cloud mask (IR window) and
rain mask (IMERG, RPB) are already stored, with the same eligibility rules as
``rocloud run`` and ``rocloud fetch-rain``. Storms with every mask stored are
written to ``<out>/complete_storms.txt``: ``rocloud run --select`` on them reads
only the masks (no Earthdata requests).

    python scripts/mask_status.py --config configs/default.yaml \
        --tracks data/raw/tracks/IBTrACS.NA.v04r01.nc data/raw/tracks/IBTrACS.EP.v04r01.nc \
        --years 1998 2025 --out outputs/mask_status
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from rocloud import imerg
from rocloud.cli import drop_seen
from rocloud.config import load_config
from rocloud.mergir import mask_path, window_bounds
from rocloud.tracks import read_tracks, select_storms
from rocloud.wind_profile import apply_outer_radius


def storm_status(tracks: pd.DataFrame, cfg: dict) -> dict:
    max_lat = cfg["quadrants"]["max_fix_lat_deg"]
    rpb = cfg.get("rpb", {}).get("enabled", False)
    n_ir = ok_ir = n_rain = ok_rain = 0
    for f in tracks.itertuples(index=False):
        if not (np.isfinite(f.r_out_km) and f.lat <= max_lat):
            continue                                   # no image requested
        bounds = window_bounds(f.lon, f.lat, f.r_out_km, cfg)
        n_ir += 1
        ok_ir += mask_path(f.time, bounds, cfg).exists()
        if rpb and imerg.available(f.time, cfg):
            n_rain += 1
            ok_rain += imerg.rain_path(f.time, bounds, cfg).exists()
    return dict(fixes=len(tracks), ir_needed=n_ir, ir_stored=ok_ir,
                rain_needed=n_rain, rain_stored=ok_rain,
                complete=(ok_ir == n_ir) and (ok_rain == n_rain))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--tracks", type=Path, nargs="+", required=True)
    p.add_argument("--years", type=int, nargs=2, metavar=("FIRST", "LAST"))
    p.add_argument("--out", type=Path, default=Path("outputs/mask_status"))
    a = p.parse_args()
    cfg = load_config(a.config)

    rows, seen = [], set()
    for path in a.tracks:
        tr = read_tracks(path, mws_unit=cfg["tracks"]["mws_unit"])
        if a.years:                                    # same rule as the CLI
            first = tr.groupby("storm_id")["time"].transform("min").dt.year
            tr = tr[first.between(*a.years)]
        tr = drop_seen(select_storms(tr, cfg), seen, path)    # same rule as the CLI
        tr = apply_outer_radius(tr, cfg)
        for sid, t in tr.groupby("storm_id", sort=False):
            rows.append(dict(file=path.name, storm_id=sid, year=t["time"].dt.year.min(),
                             **storm_status(t, cfg)))
    df = pd.DataFrame(rows)

    a.out.mkdir(parents=True, exist_ok=True)
    df.to_csv(a.out / "mask_status.csv", index=False)
    done = df.loc[df["complete"], "storm_id"]
    (a.out / "complete_storms.txt").write_text("".join(f"{s}\n" for s in done))

    tot = df[["ir_needed", "ir_stored", "rain_needed", "rain_stored"]].sum()
    print(f"storms: {len(df)} | complete (IR and rain): {len(done)}")
    print(f"IR masks  : {tot.ir_stored:>6} / {tot.ir_needed} "
          f"({100 * tot.ir_stored / max(tot.ir_needed, 1):.1f} %)")
    print(f"rain masks: {tot.rain_stored:>6} / {tot.rain_needed} "
          f"({100 * tot.rain_stored / max(tot.rain_needed, 1):.1f} %)")
    print(df.groupby("file")[["ir_needed", "ir_stored", "rain_needed", "rain_stored"]].sum())
    print(f"-> {a.out / 'complete_storms.txt'}")


if __name__ == "__main__":
    main()
