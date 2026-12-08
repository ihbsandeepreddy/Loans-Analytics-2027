"""Dashboards: portfolio queries, chart specs and a smoke run of every page."""

from __future__ import annotations

import textwrap
from datetime import date

import pytest

pd = pytest.importorskip("pandas")
alt = pytest.importorskip("altair")
pytest.importorskip("streamlit")

from lekha import review  # noqa: E402
from lekha.checks import run_checks  # noqa: E402
from lekha.intake import ingest_file  # noqa: E402
from lekha.reporting import load_run  # noqa: E402
from lekha.reporting import portfolio as pf  # noqa: E402
from lekha.schemas import Disposition  # noqa: E402
from lekha.storage import Engagement  # noqa: E402
from lekha.ui import charts  # noqa: E402

from .conftest import PII_KEY, write_csv  # noqa: E402
from .test_checks_engine import _spec  # noqa: E402

APP = __import__("pathlib").Path(__file__).resolve().parents[1] / "src" / "lekha" / "ui" / "app.py"


@pytest.fixture
def book(tmp_path, monkeypatch):
    e = Engagement.create(tmp_path / "eng")
    f = write_csv(
        tmp_path / "Loan Book.csv",
        [
            "Loan Account No,Loan Amount,Disb Date,Product",
            "L1,100,01-07-2026,TW",
            "L2,250,02-07-2026,PL",
        ],
    )
    ingest_file(e, f, date(2026, 12, 31), pii_key=PII_KEY)
    for tape, rows in (
        ("2026-11-30", ["L1,90,0,STAGE1,N,TW", "L2,240,35,STAGE2,N,PL"]),
        ("2026-12-31", ["L1,80,0,STAGE1,N,TW", "L2,240,95,STAGE3,Y,PL"]),
    ):
        p = write_csv(
            tmp_path / f"POS Report {tape}.csv",
            ["Loan Account No,As On Date,Outstanding,DPD,Stage,NPA Flag,Product"]
            + [r.replace(",", f",{tape},", 1) for r in rows],
        )
        rec = ingest_file(e, p, date.fromisoformat(tape), report="EAD", pii_key=PII_KEY)
        assert rec.status == "silver", rec.warnings
    root = tmp_path / "checks"
    _spec(root, "T-01").write_text(
        textwrap.dedent(
            """\
            -- requires: loan_master
            SELECT lan AS entity_id, disbursed_amount AS amount_at_risk FROM silver_loan_master
            """
        )
    )
    monkeypatch.setenv("LEKHA_CHECKS_DIR", str(root))
    s = run_checks(e, sheets=("a20",), catalog_root=root)
    return e, s


def test_portfolio_queries(book):
    e, _ = book
    con = pf.connect(e)
    aum = pf.aum_trend(con)
    assert set(aum["product"]) == {"TW", "PL"} and len(aum) == 4
    dpd = pf.dpd_mix(con)
    dec = dpd[dpd.tape == pd.Timestamp("2026-12-31")]
    assert dict(zip(dec.bucket, dec.loans, strict=True)) == {"Current": 1, "90+": 1}
    assert abs(dec.share_pct.sum() - 100) < 1e-9
    npa = pf.npa_trend(con)
    assert npa[(npa["product"] == "PL")].npa_pct.tolist() == [0.0, 100.0]
    mig = pf.stage_migration(con, date(2026, 11, 30), date(2026, 12, 31))
    assert ("STAGE2", "STAGE3", 1) in set(zip(mig.from_stage, mig.to_stage, mig.loans, strict=True))
    assert pf.loan_profile(con, "L2")["disbursed_amount"] == 250
    assert len(pf.loan_history(con, "L2")) == 2
    rd = pf.readiness(e).set_index("slug")
    assert rd.loc["ead", "tapes"] == 2 and not rd.loc["npa_report", "received"]
    exc = pf.exceptions_frame(con, load_run(e).exceptions)
    assert set(exc["product"]) == {"TW", "PL"}
    con.close()


def test_charts_build(book):
    e, _ = book
    con = pf.connect(e)
    aum = pf.aum_trend(con)
    sc = charts.product_scale(list(aum["product"].unique()))
    specs = [
        charts.aum_chart(aum, sc),
        charts.npa_chart(pf.npa_trend(con), sc),
        charts.disbursement_chart(pf.disbursement_trend(con), sc),
        charts.overdue_chart(pf.dpd_mix(con)),
        charts.migration_chart(
            pf.stage_migration(con, date(2026, 11, 30), date(2026, 12, 31)), "Nov", "Dec"
        ),
        charts.ranked_bars(pd.DataFrame({"g": ["a", "b"], "n": [1, 2]}), "g", "n", "t", "n"),
        charts.history_chart(pf.loan_history(con, "L2"), "dpd", "DPD"),
    ]
    for c in specs:
        assert c.to_dict()
    # a product keeps its colour whatever subset is shown
    assert sc.domain == ["PL", "TW"] and sc.range[:2] == charts.CATEGORICAL[:2]
    con.close()


@pytest.mark.parametrize("page", ["home", "readiness", "check_runs", "explorer", "portfolio"])
def test_every_page_renders(book, monkeypatch, page):
    from streamlit.testing.v1 import AppTest

    e, s = book
    review.record(e, [("T-01", "L1")], Disposition.EXPLAINED, "AB")
    monkeypatch.setenv("LEKHA_ENGAGEMENT", str(e.root))
    monkeypatch.setenv("LEKHA_UI_PAGE", page)
    at = AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    assert not at.exception, [x.value for x in at.exception]
    assert at.title
