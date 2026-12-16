"""Golden test: generate a synthetic book, run every A20 and A21 check, score against the truth.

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
A21_GROUPS = ("DS", "DT", "EC", "EI", "FN", "IP", "PB", "RE", "RG", "SA")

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
    summary = run_checks(eng, sheets=("a20", "a21"))
    return summary, score_run(summary.results_dir, tmp / name / "truth")


@pytest.fixture(scope="module")
def planted(tmp_path_factory):
    return _book(tmp_path_factory.mktemp("golden"), True)


@pytest.fixture(scope="module")
def clean(tmp_path_factory):
    return _book(tmp_path_factory.mktemp("golden"), False)


def test_every_check_runs(planted):
    summary, _ = planted
    assert len(summary.results) == 208
    failed = {r: x.message for r, x in summary.results.items() if x.status is CheckStatus.FAILED}
    assert not failed
    not_run = {r for r, x in summary.results.items() if x.status is CheckStatus.NOT_RUN}
    assert not_run == NO_DATA


def test_every_planted_case_is_found(planted):
    _, scores = planted
    missed = {
        ref: sorted(s.missed)
        for ref, s in scores.items()
        if ref.startswith(A20_GROUPS + A21_GROUPS) and s.missed and ref not in KNOWN_MISSES
    }
    assert not missed


def test_clean_book_flags_only_listings(clean):
    _, scores = clean
    flagged = {ref for ref, s in scores.items() if s.flagged and ref.startswith(A20_GROUPS)}
    assert flagged <= LISTINGS, flagged - LISTINGS


def test_advanced_analytics_find_their_planted_cases(planted):
    _, scores = planted
    a21 = {ref: s for ref, s in scores.items() if ref.startswith(A21_GROUPS) and s.planted}
    assert len(a21) >= 20
    assert all(s.found == s.planted for s in a21.values())


def test_sampling_scores_loans_from_the_same_run(planted):
    summary, _ = planted
    ds = summary.results["DS-05"]
    assert ds.status is CheckStatus.EXCEPTIONS
    rows = ds.exceptions.to_pylist()
    assert any('"selection":"risk-based"' in (r["details"] or "") for r in rows)


def test_draft_observations_rank_the_planted_fraud_high(planted):
    from lekha import settings as cfg
    from lekha.reporting import load_run
    from lekha.reporting.observations import draft, materiality

    summary, _ = planted
    e = Engagement(summary.results_dir.parents[1])
    mat = materiality(e, cfg.load_settings(e))
    assert mat["benchmark_source"] == "EAD at the cut-off" and mat["performance"] > 0
    obs = draft(load_run(e, summary.run_id), mat)
    high = {o["ref"] for o in obs if o["priority"] == "High"}
    assert {"FN-01", "BR-01"} <= high
    assert [o["no"] for o in obs] == list(range(1, len(obs) + 1))
    assert all(o["criteria"] and o["recommendation"] and o["condition"] for o in obs)


def test_rbi_and_ind_as_schedules_reconcile(planted):
    from lekha.reporting import schedules as sc
    from lekha.reporting.portfolio import connect

    summary, _ = planted
    e = Engagement(summary.results_dir.parents[1])
    con = connect(e)
    try:
        opening, closing = sc.tapes_for(con, None, None)
        assert opening < closing
        r = sc.iracp_vs_ecl(con, closing)
        tot = r["total"]
        assert tot["gross"] > 0 and r["gnpa"] > 0
        assert round(tot["iracp"] - tot["ecl"], 2) == round(tot["difference"], 2)
        assert r["impairment_reserve"] == max(tot["difference"], 0)
        m = sc.npa_movement(con, opening, closing)
        assert m["check"] == 0 and round(m["closing"], 2) == round(r["gnpa"], 2)
        sm = sc.stage_movement(con, opening, closing)
        for kind in ("gross", "ecl"):
            t = sm[kind]
            for i in range(3):
                moved = sum(t[ln][i] for ln in sm["lines"][:-1])
                assert round(moved, 2) == round(t["Closing balance"][i], 2)
        d = sc.disclosures(con, closing)
        assert round(sum(x["gross"] for x in d["security"]), 2) == round(d["gross"], 2)
        assert len(d["top20"]) == 20 and 0 < d["top20_pct"] <= 100
    finally:
        con.close()
