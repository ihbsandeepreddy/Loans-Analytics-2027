"""The clean book must pass every reference check: no false positives."""
import pytest

from lekha_synth import Config
from lekha_synth.generate import build
from lekha_synth.validate import CHECKS, run_all


def test_clean_book_has_no_findings(books, cfg):
    res = run_all(books[0], cfg)
    found = {k: sorted(v)[:5] for k, v in res.items() if v}
    assert not found


@pytest.mark.parametrize("seed", [11, 99])
def test_clean_book_other_seeds(seed):
    cfg = Config(n_loans=800, seed=seed, plant=False)
    clean = build(cfg)[0]
    res = run_all(clean, cfg)
    assert not {k: v for k, v in res.items() if v}


def test_reference_check_count():
    assert len(CHECKS) >= 75


def test_book_shape(books, cfg):
    clean = books[0]
    ead = clean["EAD"]
    assert ead.as_on_date.nunique() == 6
    assert ead.npa_flag.sum() > 0 and (ead.stage == "STAGE2").sum() > 0
    lm = clean["Loan Master"]
    assert set(lm.loan_status) >= {"ACTIVE", "CLOSED", "WRITTEN_OFF", "ASSIGNED"}
    assert set(lm.product_code) == {"TW", "CV", "PL", "HL", "LAP", "MFI"}
