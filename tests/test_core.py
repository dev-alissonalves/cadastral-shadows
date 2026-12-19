"""Minimal tests on synthetic data (no real data needed).
Run with `python -m pytest tests` or, without pytest, `python tests/test_core.py`."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from affine import Affine

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cadastral_shadows import coverage, validation  # noqa: E402

TR = Affine(10, 0, 0, 0, -10, 1000)  # 10 m cells, origin at (0, 1000), 100 x 100 grid
SHAPE = (100, 100)


def test_burn_point_disc():
    m, out = coverage.burn_points(SHAPE, TR, np.array([505.0]), np.array([495.0]), 30.0)
    assert out == 0
    # cells whose centre is within 30 m of (505, 495): a disc of 29 cells
    assert m.sum() == 29
    assert m[50, 50]  # cell that contains the point


def test_point_outside_grid_is_counted():
    _, out = coverage.burn_points(SHAPE, TR, np.array([-500.0]), np.array([-500.0]), 30.0)
    assert out == 1


def test_erosion_shrinks_and_keeps_core():
    m = np.zeros(SHAPE, bool); m[20:80, 20:80] = True
    e = coverage.erode_disk(m, 50, 10)
    assert e[50, 50] and not e[22, 50]
    assert e.sum() == (60 - 10) ** 2  # erosion by 5 cells on each side


def test_closing_fills_small_gap():
    m = np.zeros(SHAPE, bool); m[40:60, 30:49] = True; m[40:60, 51:70] = True
    assert not m[50, 50] and coverage.closing(m, coverage.closing_px(90, 10))[50, 50]


def test_cadastral_zone_urban_and_rural():
    pts = pd.DataFrame({"ARE_LOC": ["UB", "NU"], "x": [305.0, 705.0], "y": [705.0, 305.0]})
    c = coverage.cadastral_zone(SHAPE, TR, pts, 80, 50, 30)
    assert c[29, 30]            # urban pole cell survives the erosion (80 - 50 = 30 m core)
    assert c[69, 70]            # rural pole cell
    assert not c[29, 37]        # 70 m from the urban pole: eroded away


def test_split_is_deterministic_and_half():
    a = validation.make_split(["B", "A", "C", "D", "A"], 42)
    b = validation.make_split(["D", "C", "B", "A"], 42)
    pd.testing.assert_frame_equal(a, b)
    assert (a.group == "validation").sum() == 2


def test_substation_code():
    assert validation.substation("SBAU05") == "SBAU"
    assert validation.substation("123") == "123"


def test_capture_curves_toy():
    # two substations; patches 1 (2 cells, 2 targets) and 2 (1 cell, 0 targets);
    # 7 built-up cells outside the shadow, 1 target among them
    patch = np.array([1, 1, 2, 0, 0, 0, 0, 0, 0, 0])
    feeder = np.array(["F1", "F1", "F2", "F1", "F1", "F2", "F2", "F2", "F1", "F2"], dtype=object)
    sub = np.array(["S1"] * 5 + ["S2"] * 5, dtype=object)
    tgt = np.array([1, 1, 0, 0, 0, 1, 0, 0, 0, 0])
    losses = pd.DataFrame({"ntl_pct": [0.4, 0.1], "eligible": [True, True]}, index=["F1", "F2"])
    pt, fd, tot = validation.unit_tables(patch, feeder, sub, tgt, losses)
    sc = validation.strategy_curves(pt, fd, tot, pd.Series(1, index=["S1", "S2"]), [0.2, 1.0])
    assert np.isclose(sc["shadow"][0][0], 2 / 3)   # 20% of area = patch 1 = 2 of 3 targets
    assert np.isclose(sc["shadow"][0][1], 1.0)
    assert np.isclose(sc["random"][0][0], 0.2)
    assert 0.5 < sc["shadow"][1] <= 1.0


def test_sparse_labels_match_ndimage():
    rng = np.random.default_rng(0)
    m = rng.random((60, 80)) < 0.35
    ref = validation.label_patches(m)
    r, c = np.nonzero(m)
    lin = r.astype(np.int64) * 80 + c
    assert np.array_equal(validation.label_cells(lin, 80), ref[r, c])


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for n, f in tests:
        f()
        print("ok", n)
    print(f"{len(tests)} tests passed")
