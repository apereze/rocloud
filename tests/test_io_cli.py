"""Output formats and command line, byte for byte against the 2.3 files."""

import numpy as np
import pandas as pd
import pytest
import xarray as xr
import yaml

from rocloud import cli, io
from rocloud.config import REPO_ROOT, deep_merge, load_config
from rocloud.tracks import read_pa21, read_tracks

LEGACY = REPO_ROOT / "configs" / "experiments" / "legacy_v23.yaml"
REG = REPO_ROOT / "tests" / "data" / "regression"
REG_CACHE = REPO_ROOT / "data" / "interim" / "ir_regression"
CFG = load_config(LEGACY)
METRICS = ["r_ne", "r_nw", "r_sw", "r_se", "r_mean", "asymmetry", "dispersion",
           "solidity"]


def _result_from_reference(input_name, unit, ref_name, sep, first):
    """Standard result table filled with the numbers of a 2.3 output file."""
    tracks = read_pa21(REG / input_name, mws_unit=unit)
    ref = pd.read_csv(REG / ref_name, sep=sep, header=None)
    values = ref.iloc[:, first:first + 8].astype(float).replace(-9999.0, np.nan)
    values.columns = METRICS
    out = pd.concat([tracks, values], axis=1)
    out["n_clouds"], out["error"] = 1, ""
    return out


def test_legacy_dat_writer_is_byte_identical():
    result = _result_from_reference("alex2010_input.dat", "kmh",
                                     "alex2010_v23.dat", "\t", 6)
    text = io.legacy_v23_text(result, "kmh")
    assert text.encode("ascii") == (REG / "alex2010_v23.dat").read_bytes()


def test_extension_csv_writer_is_byte_identical():
    result = _result_from_reference("john2024_input.dat", "ms",
                                    "john2024_v23.dat", ",", 8)
    text = io.extension_2025_text(result)
    assert text.encode("ascii") == (REG / "john2024_v23.dat").read_bytes()


def test_netcdf_has_units_and_provenance(tmp_path):
    result = _result_from_reference("alex2010_input.dat", "kmh",
                                    "alex2010_v23.dat", "\t", 6)
    cfg = deep_merge(CFG, {"output": {"format": "netcdf"}})
    path = io.write(result, tmp_path / "AL012010", cfg)
    with xr.open_dataset(path) as ds:
        assert ds.sizes["fix"] == 32
        assert ds["r_mean"].attrs["units"] == "km"
        assert ds.attrs["config_name"] == "legacy_v23"
        assert len(ds.attrs["config_sha256"]) == 64
        assert ds.attrs["rocloud_version"]
        np.testing.assert_allclose(ds["r_mean"].values, result["r_mean"].values)


def _experiment(tmp_path, **override):
    """Copy of legacy_v23.yaml reading only the regression cache."""
    exp = deep_merge(yaml.safe_load(LEGACY.read_text()), {
        "paths": {"ir_cache": str(REG_CACHE)}, "ir": {"sources": ["cache"]},
        **override})
    path = tmp_path / "exp.yaml"
    path.write_text(yaml.safe_dump(exp))
    return path


@pytest.mark.skipif(not REG_CACHE.exists(), reason="regression IR cache not built")
@pytest.mark.parametrize("input_name, unit, fmt, ref_name, suffix", [
    ("alex2010_input.dat", "kmh", "legacy_v23_dat", "alex2010_v23.dat", ".dat"),
    ("john2024_input.dat", "ms", "extension_2025_csv", "john2024_v23.dat", ".csv"),
])
def test_cli_run_reproduces_published_files(tmp_path, input_name, unit, fmt,
                                            ref_name, suffix):
    exp = _experiment(tmp_path)
    status = cli.main(["run", "--config", str(exp), "--tracks",
                       str(REG / input_name), "--mws-unit", unit, "--format", fmt,
                       "--out", str(tmp_path / "out"), "--workers", "2"])
    assert status == 0
    written = tmp_path / "out" / (input_name.removesuffix(".dat") + suffix)
    assert written.read_bytes() == (REG / ref_name).read_bytes()
    assert (tmp_path / "out" / "rocloud.log").exists()


def test_cli_reports_failures(tmp_path):
    exp = _experiment(tmp_path, paths={"ir_cache": str(tmp_path / "empty")})
    status = cli.main(["run", "--config", str(exp), "--tracks",
                       str(REG / "john2024_input.dat"), "--mws-unit", "ms",
                       "--out", str(tmp_path / "out"), "--workers", "1"])
    assert status == 1
    errors = pd.read_csv(tmp_path / "out" / "john2024_input_errors.csv")
    assert len(errors) == 28
    assert errors["error"].str.contains("FileNotFoundError").all()


def _published_alex():
    """Published Alex 2010 block (Mendeley), records in time order."""
    text = (REG / "alex2010_database.dat").read_bytes().decode("ascii")
    lines = [ln.rstrip("\r") for ln in text.split("\n") if ln.strip()]
    return lines[0], sorted(lines[1:], key=lambda ln: (ln[:8], ln[10:14]))


def _check_database_alex(text):
    header, published = _published_alex()
    lines = text.split("\r\n")
    assert lines[-1] == ""                      # CRLF after every line
    lines = lines[:-1]
    assert lines[0] == header
    assert len(lines) - 1 == len(published) == 32
    for new, old in zip(lines[1:], published, strict=True):
        assert len(new) == 156
        assert new[:106] == old[:106]           # date ... S: as published
        assert new[106:] == "  -9999.00" * 5    # RPB not computed yet


def test_database_writer_reproduces_published_block():
    tracks = read_tracks(REG / "alex2010_pa21_block.dat", mws_unit="kmh")
    ref = pd.read_csv(REG / "alex2010_v23.dat", sep="\t", header=None)
    values = ref.iloc[:, 6:14].astype(float).replace(-9999.0, np.nan)
    values.columns = METRICS
    result = pd.concat([tracks, values], axis=1)
    _check_database_alex(io.database_text([result], CFG))


def test_database_v3_options():
    tracks = read_tracks(REG / "alex2010_pa21_block.dat", mws_unit="kmh")
    result = tracks.assign(**{c: np.nan for c in METRICS})
    result.loc[0, METRICS] = [500.0, 400.0, 300.0, 200.0, 350.0, 0.6, 0.5, 0.2]
    v3 = deep_merge(CFG, {"output": {"mws": "kt", "keep_missing_fixes": True}})
    lines = io.database_text([result], v3).split("\r\n")[:-1]
    assert lines[0].endswith(",     32,")       # all fixes kept
    assert lines[1][28:32] == "  25"           # 46.25 km/h = 25 kt
    assert lines[2][38:48] == "  -9999.00"      # fix without radii
    assert lines[2][88:106] == " -9999 -9999 -9999"   # A, D, S keep their width
    assert all(len(line) == 156 for line in lines[1:])
    legacy = io.database_text([result], CFG).split("\r\n")[:-1]
    assert legacy[0].endswith(",      1,") and len(legacy) == 2


def test_database_quadrant_columns():
    tracks = read_tracks(REG / "alex2010_pa21_block.dat", mws_unit="kmh")
    result = tracks.assign(**{c: np.nan for c in METRICS}, n_quadrants=np.nan,
                           radius_source="----")
    result.loc[0, METRICS] = [500.0, 600.0, 300.0, 400.0, 450.0, 0.5, 0.5, 0.2]
    result.loc[0, ["n_quadrants", "radius_source"]] = [3, "CWCC"]
    v3 = deep_merge(CFG, {"output": {"keep_missing_fixes": True,
                                     "quadrant_columns": True}})
    lines = io.database_text([result], v3).split("\r\n")[1:-1]
    assert all(len(line) == 168 for line in lines)
    assert lines[0].endswith("     3  CWCC")
    assert lines[1].endswith(" -9999  ----")
    # without the option the records keep the published 156 characters
    assert len(io.database_text([result], CFG).split("\r\n")[1]) == 156


@pytest.mark.skipif(not REG_CACHE.exists(), reason="regression IR cache not built")
def test_cli_writes_published_database(tmp_path):
    exp = _experiment(tmp_path)
    status = cli.main(["run", "--config", str(exp), "--tracks",
                       str(REG / "alex2010_pa21_block.dat"), "--mws-unit", "kmh",
                       "--out", str(tmp_path / "out"), "--workers", "2"])
    assert status == 0
    written = tmp_path / "out" / "NA_TCSize_2010_2010.dat"
    _check_database_alex(written.read_bytes().decode("ascii"))


def test_read_database_reads_the_published_block():
    table = io.read_database(REG / "alex2010_database.dat")
    assert len(table) == 32 and table["storm_id"].unique().tolist() == ["AL012010"]
    first = table.iloc[0]
    assert first["time"] == pd.Timestamp("2010-06-24 18:00")
    assert (first["r_ne"], first["r_mean"], first["solidity"]) == (978.27, 750.78, 0.11)


def test_database_writes_the_rpb_columns():
    tracks = read_tracks(REG / "alex2010_pa21_block.dat", mws_unit="kmh")
    result = tracks.assign(**{c: np.nan for c in METRICS})
    result.loc[0, METRICS] = [500.0, 600.0, 300.0, 400.0, 450.0, 0.5, 0.5, 0.2]
    result["rpb_ne"], result["rpb_nw"], result["rpb_sw"] = 300.0, 0.0, 250.5
    result["rpb_se"], result["rpb_mean"] = 100.0, 216.83
    line = io.database_text([result], CFG).split("\r\n")[1]
    assert line[106:156] == "    300.00      0.00    250.50    100.00    216.83"


def test_storm_in_two_basin_files_is_read_once():
    """IBTrACS NA and EP files both hold storms that cross basins (Otto 2016)."""
    na = pd.DataFrame({"storm_id": ["AL162016", "AL162016", "AL012016"]})
    ep = pd.DataFrame({"storm_id": ["AL162016", "EP012016"]})
    seen = set()
    assert len(cli.drop_seen(na, seen, "NA")) == 3
    assert list(cli.drop_seen(ep, seen, "EP")["storm_id"]) == ["EP012016"]
    assert seen == {"AL162016", "AL012016", "EP012016"}
