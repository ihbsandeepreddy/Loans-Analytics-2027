"""Golden test: generate a synthetic book, run every A20 check, score against the truth.

Needs the generator's dependencies (``pip install -r synthetic/requirements.txt``); skipped
otherwise. Synthetic data only, written to a temporary folder.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("pandas")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "synthetic"))

from lekha.checks import run_checks  # noqa: E402
from lekha.checks.golden import ingest_synthetic, score_run  # noqa: E402
from lekha.schemas import CheckStatus  # noqa: E402
from lekha.storage import Engagement  # noqa: E402

N_LOANS = 1000
SEED = 11
A20_GROUPS = ("DCI", "CR", "DL", "AC", "RR", "II", "NP", "CL", "BR", "CT")

# Planted cases a check cannot see in the data (documented in the check's header).
KNOWN_MISSES = {"II-05"}
# Checks that report "not run" on the synthetic book (none since the dictionary extensions).
NO_DATA: set[str] = set()
# Listing, ranking and analytical checks that flag a clean book by design.
LISTINGS = {
    "AC-10", "AC-14", "BR-04", "BR-05", "BR-06", "BR-07", "BR-11", "CL-07", "CT-03", "CT-04",
    "CT-05", "CT-06", "DCI-12", "DL-15", "NP-07", "NP-11",
}  # fmt: skip


def _book(tmp: Path, plant: bool):
    from lekha_synth.config import Config
    from lekha_synth.generate import generate

    name = "planted" if plant else "clean"
    generate(Config(n_loans=N_LOANS, seed=SEED, plant=plant), tmp / name)
    eng = Engagement.create(tmp / f"eng_{name}")
    recs = ingest_synthetic(tmp / name, eng, b"synthetic-key")
    bad = [
        (r.report, r.status, r.rows_rejected)
        for r in recs
        if r.status != "silver" or r.rows_rejected
    ]
    assert not bad, bad
    summary = run_checks(eng, sheets=("a20",))
    return summary, score_run(summary.results_dir, tmp / name / "truth")


@pytest.fixture(scope="module")
def planted(tmp_path_factory):
    return _book(tmp_path_factory.mktemp("golden"), True)


@pytest.fixture(scope="module")
def clean(tmp_path_factory):
    return _book(tmp_path_factory.mktemp("golden"), False)


def test_every_check_runs(planted):
    summary, _ = planted
    assert len(summary.results) == 142
    failed = {r: x.message for r, x in summary.results.items() if x.status is CheckStatus.FAILED}
    assert not failed
    not_run = {r for r, x in summary.results.items() if x.status is CheckStatus.NOT_RUN}
    assert not_run == NO_DATA


def test_every_planted_case_is_found(planted):
    _, scores = planted
    missed = {
        ref: sorted(s.missed)
        for ref, s in scores.items()
        if ref.startswith(A20_GROUPS) and s.missed and ref not in KNOWN_MISSES
    }
    assert not missed


def test_clean_book_flags_only_listings(clean):
    _, scores = clean
    flagged = {ref for ref, s in scores.items() if s.flagged and ref.startswith(A20_GROUPS)}
    assert flagged <= LISTINGS, flagged - LISTINGS
