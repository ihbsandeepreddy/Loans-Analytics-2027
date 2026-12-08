"""Synthetic NBFC loan-book generator for testing Lekhāparīkṣā checks.

    from lekha_synth import Config, generate
    generate(Config(n_loans=3000, seed=7), "out/synthetic")
"""
__version__ = "0.1.0"

from .config import Config  # noqa: E402
from .generate import build, generate  # noqa: E402

__all__ = ["Config", "build", "generate", "__version__"]
