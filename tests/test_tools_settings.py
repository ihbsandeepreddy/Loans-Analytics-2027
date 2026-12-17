"""Engagement settings, review periods, the record finder, the SQL console and the monitor."""

from __future__ import annotations

from datetime import date

import pytest

from lekha import limits, settings, tools
from lekha.api import ApiError, Service
from lekha.checks import load_catalog
from lekha.intake import ingest_file
from lekha.storage import Engagement

from .conftest import PII_KEY, write_csv


@pytest.fixture
def book(tmp_path):
    e = Engagement.create(tmp_path / "ws" / "eng")
    f = write_csv(
        tmp_path / "Loan Book.csv",
        [
            "Loan Account No,Loan Amount,Disb Date,Product",
            "L1,100,01-07-2026,PL",
            "L2,250,02-07-2026,HL",
            "l3,75,03-07-2026,PL",
        ],
    )
    ingest_file(e, f, date(2026, 12, 31), pii_key=PII_KEY)
    return e


def test_settings_round_trip_and_validation(book):
    s = settings.load_settings(book)
    assert s["outputs"]["sample_size"] == 300 and s["periods"]["mode"] == "tape"
    s["params"] = {"tolerance_abs": 5, "cash_limit_inr": "", "x": None}
    s["outputs"]["sample_size"] = "150"
    s["review"]["period_end"] = "2026-12-31"
    saved = settings.save_settings(book, s)
    assert saved["params"] == {"tolerance_abs": 5}  # blanks keep the default
    assert settings.load_settings(book)["outputs"]["sample_size"] == 150
    cat = load_catalog(sheets=("a20",))
    over = settings.check_params(book, cat)
    assert over and all(v == {"tolerance_abs": 5} for v in over.values())
    with pytest.raises(ValueError):
        settings.save_settings(book, {"periods": {"mode": "weekly"}})
    with pytest.raises(ValueError):
        settings.save_settings(book, {"review": {"period_start": "2026-12-31",
                                                  "period_end": "2026-04-01"}})  # fmt: skip


def test_parameter_catalog_groups_every_parameter():
    cat = load_catalog(sheets=("a20",))
    params = settings.parameter_catalog(cat)
    names = {p["name"] for p in params}
    assert {"tolerance_abs", "cutoff_window_days", "tenure_max_months"} <= names
    tol = next(p for p in params if p["name"] == "tolerance_abs")
    assert tol["section"] == "materiality" and len(tol["used_by"]) > 5
    assert {p["section"] for p in params} <= {k for k, _ in settings.SECTIONS}


def test_review_periods():
    tapes = [date(2026, m, d) for m, d in ((4, 30), (5, 31), (6, 30), (7, 31), (10, 31))]
    doc = lambda mode, custom=(): {"periods": {"mode": mode, "custom": list(custom)}}  # noqa: E731
    assert [p["name"] for p in settings.periods(None, tapes, doc("tape"))][0] == "30-Apr-2026"
    q = settings.periods(None, tapes, doc("quarter"))
    assert [(p["name"], p["closing_tape"]) for p in q] == [
        ("Q1 FY27", date(2026, 6, 30)),
        ("Q2 FY27", date(2026, 7, 31)),
        ("Q3 FY27", date(2026, 10, 31)),
    ]
    h = settings.periods(None, tapes + [date(2027, 3, 31)], doc("half_year"))
    assert [p["name"] for p in h] == ["H1 FY27", "H2 FY27"]
    assert [p["name"] for p in settings.periods(None, tapes, doc("year"))] == ["FY27"]
    c = settings.periods(
        None, tapes, doc("custom", [{"name": "A", "start": "2026-04-01", "end": "2026-06-30"}])
    )
    assert c[0]["tapes"] == tapes[:3] and c[0]["closing_tape"] == date(2026, 6, 30)


def test_find_records(book):
    src = tools.sources(book)
    names = {t["name"] for t in src["tables"]}
    assert {"silver_loan_master", "bronze_loan_master"} <= names
    r = tools.find_records(book, "*", "lan", "equals", " l1 ")
    assert r["total"] == 1 and r["blocks"][0]["table"] == "silver_loan_master"
    assert "_row_no" in r["blocks"][0]["columns"]
    r = tools.find_records(book, "silver_loan_master", "disbursed_amount", "greater than", "90")
    assert r["total"] == 2
    raw = tools.find_records(book, "bronze_loan_master", "Loan Account No", "contains", "L")
    assert raw["total"] == 3
    with pytest.raises(ValueError):
        tools.find_records(book, "*", "no_such_column", "equals", "x")
    with pytest.raises(ValueError):
        tools.find_records(book, "*", "lan", "equals", "")


def test_sql_console_is_read_only(book):
    r = tools.run_sql(book, "SELECT lan, disbursed_amount FROM v_loan ORDER BY lan")
    assert r["columns"] == ["lan", "disbursed_amount"] and r["total"] == 3
    assert tools.run_sql(book, "SELECT ';' AS semi")["rows"] == [[";"]]
    for bad in (
        "DROP VIEW silver_loan_master",
        "SELECT 1; SELECT 2",
        "COPY (SELECT 1) TO 'x.csv'",
        "WITH t AS (SELECT 1) INSERT INTO x SELECT * FROM t",
        "ATTACH 'x.db'",
        "",
    ):
        with pytest.raises(ValueError):
            tools.run_sql(book, bad)
    with pytest.raises(ValueError):
        tools.run_sql(book, "SELECT * FROM no_such_table")
    out = tools.export_sql(book, "SELECT * FROM v_loan")
    assert out.parent == book.root / "exports" / "sql"
    assert len(out.read_text(encoding="utf-8-sig").splitlines()) == 4


def test_system_status_and_limits(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "_LIMITS_FILE", tmp_path / "engine.json")
    monkeypatch.setattr(limits, "MEMORY_LIMIT", limits.MEMORY_LIMIT)
    monkeypatch.setattr(limits, "THREADS", limits.THREADS)
    s = tools.system_status(tmp_path)
    assert s["memory_total"] > 0 and s["cpus"] >= 1 and s["limits"]["threads"] >= 1
    out = tools.set_engine_limits({"memory_gb": 1, "threads": 1})
    assert out == {"memory_limit": "1GB", "threads": 1}
    assert (tmp_path / "engine.json").exists()
    with pytest.raises(ValueError):
        tools.set_engine_limits({"memory_gb": 0.1})
    with pytest.raises(ValueError):
        tools.set_engine_limits({"memory_limit": "1GB; DROP"})
    spill = tmp_path / "eng" / ".tmp"
    spill.mkdir(parents=True)
    (spill / "x.tmp").write_bytes(b"0" * 100)
    assert tools.clear_spill(tmp_path) == 100


def test_service_settings_find_and_sql(book):
    svc = Service(book.root.parent)
    d = svc.settings("eng")
    assert d["parameters"] and d["settings"]["outputs"]["risk_customers"] == 50
    st = d["settings"]
    st["outputs"]["risk_customers"] = 10
    assert svc.save_settings("eng", {"settings": st})["settings"]["outputs"]["risk_customers"] == 10
    assert svc.overview("eng")["steps"]["settings"]
    with pytest.raises(ApiError):
        svc.save_settings("eng", {"settings": {"periods": {"mode": "weekly"}}})
    assert svc.find("eng", {"column": "lan", "value": "L2"})["total"] == 1
    assert svc.sql("eng", {"query": "SELECT count(*) AS n FROM v_loan"})["rows"] == [[3]]
    with pytest.raises(ApiError):
        svc.sql("eng", {"query": "DELETE FROM x"})


def test_dashboard_without_tapes_is_marked_unavailable(book):
    from lekha.reporting import portfolio
    from lekha.reporting.dashboard import dashboard, distributions

    con = portfolio.connect(book)
    try:
        assert dashboard(con) == {"available": False}
        ticket = distributions(con)["ticket"]
        assert sum(b["loans"] for b in ticket) == 3 and ticket[0]["bucket"].startswith("<")
    finally:
        con.close()


def test_config_export_import_carries_settings_and_mappings_only(book, tmp_path):
    import json

    from lekha import config_io
    from lekha.workflow import confirm_mappings

    st = settings.load_settings(book)
    st["params"] = {"tolerance_abs": 7}
    st["review"]["period_end"] = "2026-12-31"
    settings.save_settings(book, st)
    confirm_mappings(book, "loan_master", {"Product": "product_code"}, pii_key=PII_KEY)
    path = config_io.write_config_file(book)
    text = path.read_text(encoding="utf-8")
    doc = json.loads(text)
    assert doc["format"] == "lekha-config" and path.parent == book.root / "exports" / "config"
    assert doc["mappings"] == {"loan_master": {"Product": "product_code"}}
    assert "L1" not in text and "Loan Book" not in text  # no rows, no file names

    other = Engagement.create(tmp_path / "ws" / "next")
    out = config_io.import_config(other, text)
    assert out["settings"] and out["reports"] == ["Loan Master"] and not out["rebuilt"]
    got = settings.load_settings(other)
    assert got["params"] == {"tolerance_abs": 7}
    assert got["review"]["period_end"] is None  # its own dates are kept by default
    assert config_io.export_config(other)["mappings"] == doc["mappings"]
    with pytest.raises(ValueError):
        config_io.import_config(other, {"settings": {}})
    with pytest.raises(ValueError):
        config_io.import_config(other, "not json")

    svc = Service(book.root.parent)
    r = svc.export_config("eng")
    assert r["path"].startswith("config/") and r["config"]["settings"]["params"]
    back = svc.import_config("eng", {"config": r["config"], "mappings": False}, None)
    assert back["settings"] and back["reports"] == []
    with pytest.raises(ApiError):
        svc.import_config("eng", {"config": {"format": "x"}}, None)


def test_window_mode_engine_stops_when_idle_or_told(tmp_path, monkeypatch):
    import threading
    import time

    from lekha import api, window

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("LEKHA_BROWSER", str(tmp_path / "edge.exe"))
    assert window.find_browser() == tmp_path / "edge.exe"
    assert window.profile_dir() == tmp_path / "local" / "Lekha" / "window"
    monkeypatch.setenv("LEKHA_BROWSER", "")
    monkeypatch.setattr(window, "_candidates", lambda: [tmp_path / "missing.exe"])
    assert window.find_browser() is None and not window.open_app_window("http://x")

    for kw in ({"idle_exit": 0.1}, {"stop": threading.Event()}):
        urls = []
        t = threading.Thread(
            target=api.serve, args=(tmp_path / "ws", 0), daemon=True,
            kwargs={"static_dir": None, "ready": urls.append, **kw},
        )  # fmt: skip
        t.start()
        time.sleep(1)
        assert urls
        if "stop" in kw:
            kw["stop"].set()
        t.join(timeout=15)
        assert not t.is_alive()
