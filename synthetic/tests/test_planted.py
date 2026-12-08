"""Planted anomalies: every case is detectable and nothing else changes."""
from lekha_synth import spec
from lekha_synth.anomalies import coverage
from lekha_synth.validate import run_all


def test_truth_file_shape(books):
    truth = books[2]
    assert len(truth) >= 180
    assert truth.case_id.is_unique
    refs = {p["ref"] for p in spec.procedures()}
    assert set(truth.check_ref) <= refs
    assert truth.check_ref.nunique() >= 130


def test_every_planted_case_is_found(books, cfg):
    planted, truth = books[1], books[2]
    res = run_all(planted, cfg)
    missed = {}
    for ref, found in res.items():
        exp = set(truth.loc[truth.check_ref == ref, "entity_id"])
        if exp - found:
            missed[ref] = sorted(exp - found)
    assert not missed


def test_no_unexplained_findings(books, cfg):
    planted, truth, touched = books[1], books[2], books[3]
    res = run_all(planted, cfg)
    stray = {}
    for ref, found in res.items():
        extra = found - set(truth.loc[truth.check_ref == ref, "entity_id"]) - touched
        if extra:
            stray[ref] = sorted(extra)
    assert not stray


def test_planting_does_not_touch_clean_tables(books):
    clean, planted = books[0], books[1]
    assert clean["Loan Master"].lan.is_unique  # the DCI-03 duplicate exists only in the planted copy
    assert not planted["Loan Master"].lan.is_unique


def test_coverage_lists_all_208(books):
    cov = coverage(books[2])
    assert len(cov) == 208
    a20 = cov[cov.sheet == "A20"]
    assert (a20.status == "planted").sum() >= 110
