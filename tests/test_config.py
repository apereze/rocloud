"""Configuration loading, merging and validation."""

import pytest
import yaml

from rocloud.config import (
    REPO_ROOT,
    ConfigError,
    config_hash,
    deep_merge,
    get,
    load_config,
    validate,
)

LEGACY = REPO_ROOT / "configs" / "experiments" / "legacy_v23.yaml"


def test_default_is_valid():
    cfg = load_config()
    assert cfg["itcz"]["lat_max_deg"] == 10.0
    assert cfg["ir"]["grid"] == "file"


def test_legacy_overrides_only_what_it_lists():
    cfg = load_config(LEGACY)
    assert cfg["name"] == "legacy_v23"
    assert cfg["itcz"]["lat_max_deg"] == 15.0
    assert cfg["ir"]["grid"] == "legacy_fixed"
    assert cfg["ir"]["legacy_grid"]["dlon"] == 0.036392212
    # inherited from default.yaml
    assert cfg["segmentation"]["min_area_km2"] == 800.0
    assert cfg["ir"]["crop"]["lat_index"] == [1648, 2748]


def test_deep_merge_does_not_mutate():
    base = {"a": {"b": 1, "c": 2}}
    out = deep_merge(base, {"a": {"b": 3}})
    assert out == {"a": {"b": 3, "c": 2}}
    assert base == {"a": {"b": 1, "c": 2}}


def test_invalid_choice_is_rejected(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump({"ir": {"grid": "mercator"}}))
    with pytest.raises(ConfigError, match="ir.grid"):
        load_config(bad)


def test_required_option_is_enforced(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump({"distance": {"method": "planar_degrees"}}))
    with pytest.raises(ConfigError, match="km_per_deg"):
        load_config(bad)


def test_hash_is_stable_and_sensitive():
    cfg = load_config(LEGACY)
    assert config_hash(cfg) == config_hash(load_config(LEGACY))
    other = deep_merge(cfg, {"itcz": {"lat_max_deg": 10.0}})
    assert config_hash(other) != config_hash(cfg)
    assert get(other, "itcz.lat_max_deg") == 10.0


def test_fraction_out_of_range_is_rejected(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump({"search": {"min_inside_fraction": 1.5}}))
    with pytest.raises(ConfigError, match="min_inside_fraction"):
        load_config(bad)


def test_pixel_edges_needs_the_image_grid():
    # legacy_v23 has the fixed grid of 2.3 (and its legacy_grid block)
    cfg = deep_merge(load_config(LEGACY), {"segmentation": {"polygons": "pixel_edges"}})
    with pytest.raises(ConfigError, match="needs ir.grid"):
        validate(cfg)
    validate(deep_merge(cfg, {"ir": {"grid": "file"}}))


def test_edge_connectivity_needs_new_polygons():
    cfg = deep_merge(load_config(LEGACY), {"segmentation": {"connectivity": 4}})
    with pytest.raises(ConfigError, match="needs segmentation.polygons"):
        validate(cfg)
    validate(deep_merge(cfg, {"segmentation": {"polygons": "make_valid"}}))


def test_make_valid_cannot_keep_corner_joined_clouds():
    cfg = deep_merge(load_config(LEGACY), {"segmentation": {"polygons": "make_valid"}})
    with pytest.raises(ConfigError, match="needs segmentation.connectivity"):
        validate(cfg)


def test_pixel_cut_needs_the_image_grid():
    cfg = deep_merge(load_config(LEGACY), {"itcz": {"cut_method": "pixels"}})
    with pytest.raises(ConfigError, match="needs ir.grid"):
        validate(cfg)
    validate(deep_merge(cfg, {"ir": {"grid": "file"}}))
