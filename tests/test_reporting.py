"""Review log, run read-back and the Excel working papers."""

from __future__ import annotations

import json
import textwrap
from datetime import date

import openpyxl
import pytest

from lekha import review
from lekha.checks import run_checks
from lekha.cli import main
from lekha.intake import ingest_file
from lekha.reporting import (
    check_table,
    closure_checklist,
    list_runs,
    load_run,
    write_summary_pdf,
    write_working_papers,
)
from lekha.schemas import Disposition
from lekha.storage import Engagement
from lekha.storage.parquet import LayerWriteError

from .conftest import PII_KEY, write_csv
from .test_checks_engine import _spec


@pytest.fixture
def ran(tmp_path):
    e = Engagement.create(tmp_path / "eng")
    f = write_csv(
        tmp_path / "Loan Book.csv",
        ["Loan Account No,Loan Amount,Disb Date", "L1,100,01-07-2026", "L2,250,02-07-2026"],
    )
    ingest_file(e, f, date(2026, 12, 31), pii_key=PII_KEY)
    root = tmp_path / "checks"
    _spec(root, "T-01").write_text(
        textwrap.dedent(
            """\
            -- requires: loan_master
            -- severity High = actual > 200
            SELECT lan AS entity_id, disbursed_amount AS actual, disbursed_amount AS amount_at_risk,
                   'above limit' AS reason, 'x' || lan AS note
            FROM silver_loan_master
            """
        )
    )
    _spec(root, "T-02", reports=("EAD",)).write_text("SELECT lan AS entity_id FROM silver_ead\n")
    s = run_checks(e, sheets=("a20",), catalog_root=root)
    return e, s, root


def test_run_manifest_and_listing(ran):
    e, s, _ = ran
    m = json.loads((s.results_dir / "run.json").read_text())
    assert m["run_id"] == s.run_id and m["period_end"] == "2026-12-31"
    assert [ld["report"] for ld in m["loads"]] == ["loan_master"]
    assert len(m["loads"][0]["sha256"]) == 64
    assert [r["run_id"] for r in list_runs(e)] == [s.run_id]


def test_dispositions_latest_wins_and_review_status(ran, monkeypatch):
    e, s, root = ran
    monkeypatch.setenv("LEKHA_CHECKS_DIR", str(root))
    run = load_run(e)
    assert set(run.exceptions.column("status").to_pylist()) == {"Open"}
    review.record(e, [("T-01", "L1")], Disposition.FOLLOW_UP, "AB", "ask client", s.run_id)
    review.record(e, [("T-01", "L1"), ("T-01", "L2")], Disposition.EXPLAINED, "AB", "agreed")
    with pytest.raises(ValueError):
        review.record(e, [("T-01", "L1")], "Not a status", "AB")
    with pytest.raises(ValueError):
        review.record(e, [("T-01", "L1")], Disposition.EXPLAINED, " ")
    latest = {r["entity_id"]: r["status"] for r in review.latest(e).to_pylist()}
    assert latest == {"L1": Disposition.EXPLAINED.value, "L2": Disposition.EXPLAINED.value}
    rows = {r["ref"]: r for r in check_table(load_run(e))}
    assert rows["T-01"]["status"] == "Reviewed" and rows["T-01"]["open"] == 0
    assert rows["T-01"]["high"] == 1 and rows["T-01"]["medium"] == 1
    assert rows["T-02"]["status"] == "Not run, data not received"


def test_working_papers_workbook(ran, monkeypatch, tmp_path):
    e, s, root = ran
    monkeypatch.setenv("LEKHA_CHECKS_DIR", str(root))
    review.record(e, [("T-01", "L2")], Disposition.MISSTATEMENT, "CD", "over limit")
    out = write_working_papers(e)
    assert out.parent == e.root / "exports" / f"run_id={s.run_id}"
    wb = openpyxl.load_workbook(out, read_only=True)
    assert wb.sheetnames == ["Run", "A27 Closure", "A20", "Exception Log", "T-01"]
    a27 = list(wb["A27 Closure"].iter_rows(values_only=True))
    head27 = a27[3]
    assert head27[:3] == ("Sl No.", "Particulars", "Working Paper")
    tracker = next(
        r for r in a27 if len(r) > 1 and r[1] == "Issue Tracker with responses - All Areas"
    )
    assert tracker[2] == "P" and tracker[4] == "O"
    assert str(tracker[head27.index("Status")]).startswith("=IF(AND(C")
    a20 = list(wb["A20"].iter_rows(values_only=True))
    head = a20[0]
    t01 = next(r for r in a20 if r[0] == "T-01")
    assert t01[head.index("Status")] == "Run, exceptions to review"
    assert t01[head.index("Exceptions")] == 2 and t01[head.index("Open")] == 1
    log = list(wb["Exception Log"].iter_rows(values_only=True))
    assert log[1][2] == "L2" and log[1][log[0].index("Disposition")] == "Misstatement"
    tab = list(wb["T-01"].iter_rows(values_only=True))
    assert "note" in tab[1] and "reason" in tab[1]
    run_sheet = list(wb["Run"].iter_rows(values_only=True))
    assert any(r and r[0] == "loan_master" for r in run_sheet)
    with pytest.raises(LayerWriteError):
        write_working_papers(e, out=out)
    capped = write_working_papers(e, out=tmp_path / "capped.xlsx", max_rows=1)
    log = list(
        openpyxl.load_workbook(capped, read_only=True)["Exception Log"].iter_rows(values_only=True)
    )
    assert "First 1 of 2 rows" in log[1][0]


def test_cli_export(ran, monkeypatch, capsys):
    e, _, root = ran
    monkeypatch.setenv("LEKHA_CHECKS_DIR", str(root))
    assert main(["export", str(e.root)]) == 0
    assert "working_papers_" in capsys.readouterr().out


def test_closure_checklist(ran, monkeypatch):
    e, s, root = ran
    monkeypatch.setenv("LEKHA_CHECKS_DIR", str(root))
    rows = {r["particulars"]: r for r in closure_checklist(load_run(e), working_papers=False)}
    assert len(rows) == 19
    tracker = rows["Issue Tracker with responses - All Areas"]
    assert tracker["checks"] == 2 and tracker["open"] == 2
    assert (tracker["working_paper"], tracker["data_status"], tracker["analytics"]) == (
        "O",
        "O",  # T-02 had no EAD
        "O",
    )
    assert "not run: T-02" in tracker["basis"]
    assert rows["GST"]["analytics"] == "N/A" and rows["GST"]["status"] == "O"
    review.record(e, [("T-01", "L1"), ("T-01", "L2")], Disposition.EXPLAINED, "AB", "ok")
    tracker = {r["particulars"]: r for r in closure_checklist(load_run(e), working_papers=True)}[
        "Issue Tracker with responses - All Areas"
    ]
    assert tracker["working_paper"] == "P" and tracker["open"] == 0
    assert tracker["analytics"] == "O"  # still one check not run


def test_summary_pdf(ran, monkeypatch, capsys):
    pytest.importorskip("reportlab")
    e, s, root = ran
    monkeypatch.setenv("LEKHA_CHECKS_DIR", str(root))
    out = write_summary_pdf(e)
    assert out.parent == e.root / "exports" / f"run_id={s.run_id}"
    assert out.read_bytes()[:5] == b"%PDF-" and out.stat().st_size > 2000
    with pytest.raises(LayerWriteError):
        write_summary_pdf(e, out=out)
    assert main(["summary", str(e.root)]) == 0
    assert "summary_" in capsys.readouterr().out


def test_client_text_is_never_a_formula_in_the_working_papers(ran, tmp_path, monkeypatch):
    e, _, root = ran
    monkeypatch.setenv("LEKHA_CHECKS_DIR", str(root))
    run = load_run(e)
    first, second = run.exceptions.to_pylist()[:2]
    for row, comment in ((first, "=HYPERLINK(1)"), (second, "bell" + chr(7) + "here")):
        item = (row["check_ref"], row["entity_id"])
        review.record(e, [item], Disposition.FOLLOW_UP, "SR", comment, None)
    wb = openpyxl.load_workbook(write_working_papers(e, out=tmp_path / "wp.xlsx"))
    cells = [c for ws in wb for row in ws.iter_rows() for c in row]
    hostile = [c for c in cells if c.value == "=HYPERLINK(1)"]
    assert hostile and all(c.data_type == "s" for c in hostile)
    assert any(c.value == "bellhere" for c in cells)
    # The only formulas left are the A27 status column's own.
    assert all(str(c.value).startswith("=IF(AND(") for c in cells if c.data_type == "f")


def test_summary_pdf_treats_markup_in_messages_as_text(ran, monkeypatch):
    pytest.importorskip("reportlab")
    e, _, root = ran
    _spec(root, "T-03").write_text("SELECT lan AS entity_id FROM '<b> & <unclosed'")
    run_checks(e, sheets=("a20",), catalog_root=root)
    monkeypatch.setenv("LEKHA_CHECKS_DIR", str(root))
    assert write_summary_pdf(e).read_bytes()[:5] == b"%PDF-"
