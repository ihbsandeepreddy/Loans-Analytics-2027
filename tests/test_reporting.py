"""Review log, run read-back and the Excel working papers."""

from __future__ import annotations

import json
import textwrap
from datetime import date

import openpyxl
import pytest

from lekha import review, workflow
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


def _rows(ws):
    return [r for r in ws.iter_rows(values_only=True)]


def _table(ws):
    """The sheet's main table: header row (row 9) and the rows under it."""
    rows = _rows(ws)
    return rows[8], rows[9:]


def test_working_papers_workbook(ran, monkeypatch, tmp_path):
    e, s, root = ran
    monkeypatch.setenv("LEKHA_CHECKS_DIR", str(root))
    review.record(e, [("T-01", "L2")], Disposition.MISSTATEMENT, "CD", "over limit")
    out = write_working_papers(e)
    assert out.parent == e.root / "exports" / f"run_id={s.run_id}"
    assert out.name.startswith("Analytics_Workbook_")
    wb = openpyxl.load_workbook(out, read_only=True)
    assert wb.sheetnames == [
        "How to use",
        "Summary",
        "Charts - MIS and risk",
        "Materiality",
        "Draft observations",
        "Analytics lead sheet",
        "Exception register",
        "LAN-wise exceptions",
        "Customer risk profile",
        "TOC-TOD sample",
        "Trend analysis",
        "RBI and Ind AS schedules",
        "Control totals",
        "Data profile",
        "Review and sign-off",
    ]
    assert not any("A27" in n or "A20" in n for n in wb.sheetnames)
    head, body = _table(wb["Analytics lead sheet"])
    t01 = next(r for r in body if r[1] == "T-01")
    assert t01[head.index("Status")] == "Run, exceptions to review"
    assert t01[head.index("Exceptions")] == 2 and t01[head.index("Open")] == 1
    head, body = _table(wb["Exception register"])
    assert "Entity" not in head and "Entity Type" not in head
    assert head[:5] == ("S.No", "Analytic ref", "Analytic", "What was found", "Severity")
    l2 = next(r for r in body if r[head.index("Record key value")] == "L2")
    assert l2[head.index("Record key (standard column)")] == "lan"
    assert l2[head.index("LAN")] == "L2"
    assert l2[head.index("Disposition")] == "Misstatement"
    assert l2[head.index("What was found")].startswith("Above limit.")
    assert l2[head.index("Other details")] == "note: xL2"
    head, body = _table(wb["LAN-wise exceptions"])
    assert {r[0] for r in body} == {"L1", "L2"}
    # CSV lists beside the workbook hold every exception
    csv_dir = out.with_name(out.stem + "_csv")
    reg = (csv_dir / "exception_register.csv").read_text(encoding="utf-8-sig").splitlines()
    assert len(reg) == 3 and (csv_dir / "loan_master.csv").exists()
    # house style: widths 45 for text columns, 15 for others; header wraps
    ws = openpyxl.load_workbook(out)["Exception register"]
    assert ws.column_dimensions["D"].width == 45 and ws.column_dimensions["B"].width == 15
    assert ws["D9"].alignment.wrap_text and not ws["D10"].alignment.wrap_text
    assert ws.sheet_view.showGridLines is False
    totals = _rows(wb["Control totals"])
    assert any(r and r[0] == "Loan Master" for r in totals)
    with pytest.raises(LayerWriteError):
        write_working_papers(e, out=out)
    capped = write_working_papers(e, out=tmp_path / "capped.xlsx", max_rows=1)
    rows = _rows(openpyxl.load_workbook(capped, read_only=True)["Exception register"])
    assert "first 1 of 2 rows" in rows[9][0]
    assert workflow.list_exports(e)[-1] == out or out in workflow.list_exports(e)
    assert csv_dir in workflow.list_exports(e)


def test_cli_export(ran, monkeypatch, capsys):
    e, _, root = ran
    monkeypatch.setenv("LEKHA_CHECKS_DIR", str(root))
    assert main(["export", str(e.root)]) == 0
    assert "Analytics_Workbook_" in capsys.readouterr().out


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
    # The only formulas are the workbook's own (links, totals, trends).
    own = ('=HYPERLINK("#', '=HYPERLINK("wp_csv/', "=SUM(", "=SUBTOTAL(", "=IFERROR(")
    assert all(str(c.value).startswith(own) for c in cells if c.data_type == "f")


def test_summary_pdf_treats_markup_in_messages_as_text(ran, monkeypatch):
    pytest.importorskip("reportlab")
    e, _, root = ran
    _spec(root, "T-03").write_text("SELECT lan AS entity_id FROM '<b> & <unclosed'")
    run_checks(e, sheets=("a20",), catalog_root=root)
    monkeypatch.setenv("LEKHA_CHECKS_DIR", str(root))
    assert write_summary_pdf(e).read_bytes()[:5] == b"%PDF-"


def test_workbook_charts_sheet(ran, monkeypatch):
    """The charts sheet is written even for a small book; each chart sits beside its data."""
    e, _, root = ran
    monkeypatch.setenv("LEKHA_CHECKS_DIR", str(root))
    wb = openpyxl.load_workbook(write_working_papers(e))
    ws = wb["Charts - MIS and risk"]
    assert ws["A1"].value
    for ch in ws._charts:
        assert ch.anchor._from.col == 7  # column H, right of the A-F table
