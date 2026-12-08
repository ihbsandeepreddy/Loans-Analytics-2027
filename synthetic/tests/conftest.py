import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lekha_synth import Config  # noqa: E402
from lekha_synth.generate import build  # noqa: E402


@pytest.fixture(scope="session")
def cfg():
    return Config(n_loans=1500, seed=2027)


@pytest.fixture(scope="session")
def books(cfg):
    """(clean, planted, truth, touched) for one small book."""
    return build(cfg)
