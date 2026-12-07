"""Integrity of the frozen ROCLOUD 2.3 references used by the regression test.

These checks guard against accidental edits or line-ending conversion of the
reference files; the numerical regression itself is added in v2.3.1.
"""

import hashlib
from pathlib import Path

import pandas as pd
import pytest

REG = Path(__file__).parent / "data" / "regression"
LEGACY = Path(__file__).parents[1] / "legacy"

# input files: PA21 / W06 per-storm format read by data_lec
INPUT_COLS = ["date", "time", "lat", "lon", "MWS", "CPSL",
              "ERMWS", "R34", "R50", "R64", "R100", "TCOR"]
# 2000-2020 output written by save_df (tab separated, 14 columns)
ALEX_V23_COLS = ["date", "time", "lat", "lon", "MWS", "CPSL",
                 "rne", "rnw", "rsw", "rse", "Rp", "A", "D", "S"]
# 2021-2024 output written by rocloud.ipynb (comma separated, 16 columns)
JOHN_V23_COLS = ["dd", "mm", "yy", "hh", "lat", "lon", "R34", "R",
                 "rne", "rnw", "rsw", "rse", "Rp", "A", "D", "S"]


def _sums(folder: Path) -> dict[str, str]:
    lines = (folder / "SHA256SUMS").read_text().splitlines()
    pairs = (ln.split(maxsplit=1) for ln in lines)
    return {name.strip(): digest for digest, name in pairs}


@pytest.mark.parametrize("folder", [REG, LEGACY], ids=["regression", "legacy"])
def test_frozen_files_unchanged(folder):
    for name, digest in _sums(folder).items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest, name


@pytest.mark.parametrize(
    "fname, sep, cols, nrows",
    [
        ("alex2010_input.dat", ",", INPUT_COLS, 32),
        ("alex2010_v23.dat", "\t", ALEX_V23_COLS, 32),
        ("john2024_input.dat", ",", INPUT_COLS, 28),
        ("john2024_v23.dat", ",", JOHN_V23_COLS, 28),
    ],
)
def test_reference_shapes(fname, sep, cols, nrows):
    df = pd.read_csv(REG / fname, sep=sep, header=None)
    assert df.shape == (nrows, len(cols))


def test_inputs_and_outputs_aligned():
    # each output row must correspond to the same fix of its input
    a_in = pd.read_csv(REG / "alex2010_input.dat", header=None, names=INPUT_COLS)
    a_out = pd.read_csv(REG / "alex2010_v23.dat", sep="\t", header=None,
                        names=ALEX_V23_COLS)
    assert (a_in["date"] == a_out["date"]).all()
    assert (a_in["time"] == a_out["time"]).all()

    j_in = pd.read_csv(REG / "john2024_input.dat", header=None, names=INPUT_COLS)
    j_out = pd.read_csv(REG / "john2024_v23.dat", header=None, names=JOHN_V23_COLS)
    j_date = j_out["yy"] * 10000 + j_out["mm"] * 100 + j_out["dd"]
    assert (j_in["date"] == j_date).all()
    assert (j_in["time"] // 100 == j_out["hh"]).all()
    # outer radius passed through unchanged
    assert (j_in["TCOR"] == j_out["R"]).all()
