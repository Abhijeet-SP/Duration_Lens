import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from scenarios import shock_bps


def test_shock_interpolation():
    # Steepening: 2Y +10, 5Y +15, 10Y +30, 20Y +40
    assert shock_bps("steepening", 1) == 10        # flat below 2Y
    assert shock_bps("steepening", 7.5) == pytest.approx(22.5)
    assert shock_bps("steepening", 35) == 40       # flat beyond 20Y
    assert shock_bps("flattening", 16) == pytest.approx(15)
    assert shock_bps("parallel +25", 40) == 25
