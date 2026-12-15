"""Configuration: YAML defaults plus experiment overrides.

``load_config("configs/experiments/legacy_v23.yaml")`` reads
``configs/default.yaml``, merges the experiment over it key by key and checks
every option against the choices the package knows. The result is a plain
nested dict; :func:`config_hash` gives a stable fingerprint that is written in
the metadata of every product.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "configs" / "default.yaml"

# allowed values of the categorical options; "v3" values exist but are only
# implemented in 3.0.0
CHOICES = {
    "tracks.mws_unit": {"kt", "kmh", "ms"},
    "ir.time_rule": {"floor_hour", "nearest_half_hour"},
    "ir.grid": {"legacy_fixed", "file"},
    "search.circle": {"planar_degrees", "geodesic"},
    "quadrants.method": {"geographic_boxes", "azimuth"},
    "ir.domain": {"crop", "window"},
    "ir.window.cache": {"masks", "none"},
    "tracks.selection": {"none", "box"},
    "rpb.enabled": {True, False},
    "rpb.keep_center_rain": {True, False},
    "ir.access": {"dap4_subset", "opendap"},
    "rpb.access": {"dap4_subset", "opendap"},
    "rpb.time_window": {"half_hour_after", "hour_centered", "three_hour_centered"},
    "distance.method": {"planar_degrees", "geodesic"},
    "metrics.asymmetry_quadrants": {"all", "valid"},
    "metrics.dispersion_denominator": {"quadrant_radius", "r_out"},
    "metrics.solidity_denominator": {"arc_polygon_v23", "convex_hull"},
    "output.format": {"database", "legacy_v23_dat", "extension_2025_csv", "netcdf"},
    "output.mws": {"kt", "kmh_truncated"},
    "search.keep_center_cloud": {True, False},
    "itcz.north_branch": {True, False},
    "segmentation.polygons": {"opencv_raw", "make_valid", "pixel_edges"},
    "segmentation.connectivity": {4, 8},
    "itcz.cut_method": {"polygon", "pixels"},
    "metrics.missing_quadrant_radius": {"zero", "r_out"},
    "output.quadrant_columns": {True, False},
    "outer_radius.source": {"track", "w06"},
    "outer_radius.rmax_variant": {"pa21", "w06"},
}
# options that must be present when another option takes a given value
REQUIRES = {
    ("ir.grid", "legacy_fixed"): ["ir.legacy_grid"],
    ("distance.method", "planar_degrees"): [
        "distance.km_per_deg_radii", "distance.km_per_deg_dispersion"],
}

# options that only work together with a given value of another option
COMPATIBLE = {
    ("segmentation.polygons", "pixel_edges"): ("ir.grid", {"file"}),
    ("itcz.cut_method", "pixels"): ("ir.grid", {"file"}),
    ("ir.domain", "window"): ("ir.grid", {"file"}),
    ("rpb.enabled", True): ("ir.grid", {"file"}),
    ("segmentation.connectivity", 4): ("segmentation.polygons",
                                       {"make_valid", "pixel_edges"}),
    # make_valid deletes the one-pixel links, it cannot keep corner-joined clouds
    ("segmentation.polygons", "make_valid"): ("segmentation.connectivity", {4}),
}

# numeric options and their allowed closed interval
RANGES = {
    "run.stall_timeout_s": (30.0, 86400.0),
    "search.min_inside_fraction": (0.0, 1.0),
    "search.min_inside_area_km2": (0.0, 1.0e7),
    "outer_radius.threshold_ms": (0.1, 30.0),
    "ir.window.margin_deg": (1.0, 40.0),
    "tracks.min_fixes": (1, 1000),
    "tracks.cut_after_lat_deg": (0.0, 90.0),
    "rpb.threshold_mm_h": (0.01, 100.0),
    "rpb.min_inside_fraction": (0.0, 1.0),
    "rpb.min_inside_area_km2": (0.0, 1.0e7),
    "rpb.min_contour_points": (1, 10000),
}


class ConfigError(ValueError):
    """Invalid or incomplete configuration."""


def deep_merge(base: dict, override: dict) -> dict:
    """Return ``base`` updated recursively with ``override`` (inputs untouched)."""
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def get(cfg: dict, dotted: str):
    """Value of ``"section.key"``; raises ConfigError if it is missing."""
    node = cfg
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            raise ConfigError(f"missing option: {dotted}")
        node = node[part]
    return node


def validate(cfg: dict) -> None:
    for dotted, allowed in CHOICES.items():
        value = get(cfg, dotted)
        if value not in allowed:
            raise ConfigError(f"{dotted} = {value!r}; allowed: {sorted(allowed)}")
    for (dotted, value), needed in REQUIRES.items():
        if get(cfg, dotted) == value:
            for other in needed:
                get(cfg, other)
    for (dotted, value), (other, allowed) in COMPATIBLE.items():
        if get(cfg, dotted) == value and get(cfg, other) not in allowed:
            raise ConfigError(f"{dotted} = {value!r} needs {other} in "
                              f"{sorted(allowed)}")
    for dotted, (lo, hi) in RANGES.items():
        value = get(cfg, dotted)
        if not isinstance(value, int | float) or not lo <= value <= hi:
            raise ConfigError(f"{dotted} = {value!r}; must be a number in [{lo}, {hi}]")


def load_config(experiment: str | Path | None = None,
                default: str | Path = DEFAULT_CONFIG) -> dict:
    """Default configuration, optionally overridden by an experiment file."""
    cfg = yaml.safe_load(Path(default).read_text(encoding="utf-8"))
    if experiment is not None:
        override = yaml.safe_load(Path(experiment).read_text(encoding="utf-8"))
        cfg = deep_merge(cfg, override)
    validate(cfg)
    return cfg


def config_hash(cfg: dict) -> str:
    """SHA-256 of the configuration in canonical JSON (key order irrelevant)."""
    text = json.dumps(cfg, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
