"""lekha.api: the local JSON API behind the desktop app."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from datetime import date
from decimal import Decimal
from http.server import ThreadingHTTPServer

import pytest

pytest.importorskip("pandas")

from lekha import workflow  # noqa: E402
from lekha.api import ApiError, Service, jsonable, make_handler  # noqa: E402

LOAN_BOOK = (
    "Loan Account No,Loan Amount,Disb Date,Product\nL1,100,01-07-2026,TW\nL2,250,02-07-2026,PL\n"
)
POS = (
    "Loan Account No,As On Date,Outstanding,DPD,Stage,NPA Flag,Product,Branch Remarks\n"
    "L1,2026-12-31,80,0,STAGE1,N,TW,ok\nL2,2026-12-31,240,95,STAGE3,Y,PL,x\n"
)


def _wait(svc: Service, job: dict) -> dict:
    for _ in range(600):
        job = svc.job(job["id"])
        if job["state"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_jsonable():
    assert jsonable({"a": Decimal("1.50"), "d": date(2026, 12, 31), "n": float("nan")}) == {
        "a": "1.50",
        "d": "2026-12-31",
        "n": None,
    }


def test_workflow_through_the_service(tmp_path):
    svc = Service(tmp_path / "ws")
    assert svc.state()["engagements"] == []
    assert svc.state()["catalog"]["a20"]["implemented"] == 142
    with pytest.raises(ApiError):
        svc.create("../x")
    svc.create("eng")
    assert svc.state()["engagements"] == ["eng"]
    with pytest.raises(ApiError) as exc:
        svc.overview("nope")
    assert exc.value.status == 404

    with pytest.raises(ApiError, match="tape"):
        svc.upload("eng", "Loan Book.csv", LOAN_BOOK.encode(), {}, "k1")
    with pytest.raises(ApiError, match="CSV"):
        svc.upload("eng", "Loan Book.xls", b"x", {"tape": "2026-12-31"}, "k1")
    out = svc.upload("eng", "Loan Book.csv", LOAN_BOOK.encode(), {"tape": "2026-12-31"}, "k1")
    assert out["ok"] and out["report"] == "loan_master" and out["status"] == "silver"
    with pytest.raises(ApiError, match="PII key does not match"):
        svc.upload("eng", "POS Report.csv", POS.encode(), {"tape": "2026-12-31"}, "k2")
    folder = tmp_path / "files"
    folder.mkdir()
    (folder / "POS Report.csv").write_text(POS, encoding="utf-8")
    assert svc.folder(str(folder)) == {"files": ["POS Report.csv"]}
    outs = svc.load_folder("eng", {"folder": str(folder), "tape": "2026-12-31"}, "k1")
    assert outs[0]["report"] == "ead", outs

    o = svc.overview("eng", "k1")
    assert o["key_status"] == "match"
    assert o["steps"]["load"] and o["steps"]["readiness"] and not o["steps"]["run"]

    # Every header of the file is listed, including the ones that map to nothing.
    ead = next(r for r in svc.mapping("eng") if r["report"] == "ead")
    headers = {h["header"]: h for h in ead["headers"]}
    assert "Branch Remarks" in headers and headers["Branch Remarks"]["review"]
    recs = svc.save_mapping("eng", {"report": "ead", "updates": {"Branch Remarks": None}}, "k1")
    assert recs[0]["status"] == "silver"
    ead = next(r for r in svc.mapping("eng") if r["report"] == "ead")
    assert {h["header"]: h["method"] for h in ead["headers"]}["Branch Remarks"] == "ignored"
    with pytest.raises(ApiError):
        svc.save_mapping("eng", {"report": "ead", "updates": {"Product": "no_such"}}, "k1")

    ready = {r["slug"]: r for r in svc.readiness("eng")}
    assert ready["ead"]["received"] and not ready["customer_master"]["received"]
    p = svc.portfolio("eng")
    assert p["latest_tape"] == "2026-12-31" and {x["product"] for x in p["products"]} == {
        "TW",
        "PL",
    }
    assert svc.lan("eng", "L2")["history"][0]["dpd"] == 95

    job = _wait(svc, svc.start_run("eng", {"sheets": ["a20"]}))
    assert job["state"] == "done", job
    assert job["done"] == job["total"] > 100
    run_id = job["result"]["run_id"]
    assert svc.runs("eng")[0]["run_id"] == run_id
    checks = svc.checks("eng", run_id)["checks"]
    assert len(checks) == 142
    exc = svc.exceptions("eng", run_id, {})
    assert exc["counts"]["total"] == exc["matching"] > 0
    first = exc["rows"][0]
    assert first["status"] == "Open" and first["title"]

    with pytest.raises(ApiError, match="initials"):
        svc.dispose(
            "eng", {"items": [[first["check_ref"], first["entity_id"]]], "status": "Misstatement"}
        )
    svc.dispose(
        "eng",
        {
            "items": [[first["check_ref"], first["entity_id"]]],
            "status": "Misstatement",
            "reviewer": "SR",
            "run_id": run_id,
        },
    )
    after = svc.exceptions("eng", run_id, {"status": "closed"})
    # A decision applies to every exception of that check and entity (all tapes).
    same = [
        r
        for r in exc["rows"]
        if (r["check_ref"], r["entity_id"]) == (first["check_ref"], first["entity_id"])
    ]
    assert after["matching"] == len(same)
    assert after["counts"]["open"] == exc["counts"]["open"] - len(same)
    assert svc.overview("eng")["open_exceptions"] == after["counts"]["open"]

    assert len(svc.closure("eng", run_id)) == 19
    out = svc.export("eng", {"kind": "xlsx", "run_id": run_id})
    assert out["file"].startswith("working_papers_")
    files = svc.exports("eng")
    assert files[0]["kind"] == "Excel working papers"
    assert svc.export_file("eng", files[0]["path"]).is_file()
    with pytest.raises(ApiError):
        svc.export_file("eng", "../manifest.json")
    assert svc.overview("eng")["steps"]["outputs"]


def test_one_task_at_a_time(tmp_path):
    svc = Service(tmp_path)
    svc.create("eng")
    gate = threading.Event()
    job = svc._start_job("Slow", "eng", lambda j: gate.wait(5))
    with pytest.raises(ApiError) as exc:
        svc.create("other")
    assert exc.value.status == 409 and "Slow" in exc.value.message
    gate.set()
    assert _wait(svc, job)["state"] == "done"
    svc.create("other")  # the lock is free again
    bad = _wait(svc, svc._start_job("Bad", "eng", lambda j: 1 / 0))
    assert bad["state"] == "failed" and "ZeroDivisionError" in bad["error"]
    svc.create("third")  # a failed task frees the lock too


def test_synthetic_book_folder_is_not_an_engagement(tmp_path):
    workflow.create_engagement(tmp_path, "demo")
    book = tmp_path / "demo-synthetic-book"
    book.mkdir()
    (book / "manifest.json").write_text("{}")
    assert [p.name for p in workflow.list_engagements(tmp_path)] == ["demo"]


@pytest.fixture
def server(tmp_path):
    static = tmp_path / "dist"
    static.mkdir()
    (static / "index.html").write_text(
        '<html><head><meta name="lekha-token" content=""></head></html>', encoding="utf-8"
    )
    svc = Service(tmp_path / "ws")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), None)
    port = httpd.server_address[1]
    httpd.RequestHandlerClass = make_handler(svc, "tok", static, port)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{port}"
    httpd.shutdown()
    httpd.server_close()


def _req(url, method="GET", headers=None, body=None):
    r = urllib.request.Request(url, method=method, headers=headers or {}, data=body)
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_http_security_and_token(server):
    status, body = _req(server + "/")
    assert status == 200 and b'content="tok"' in body
    assert _req(server + "/api/state")[0] == 403
    assert _req(server + "/api/state", headers={"X-Lekha-Token": "bad"})[0] == 403
    assert (
        _req(server + "/api/state", headers={"X-Lekha-Token": "tok", "Host": "evil.com"})[0] == 403
    )
    status, body = _req(server + "/api/state", headers={"X-Lekha-Token": "tok"})
    assert status == 200 and json.loads(body)["engagements"] == []
    h = {"X-Lekha-Token": "tok", "Content-Type": "application/json"}
    status, body = _req(server + "/api/engagements", "POST", h, json.dumps({"name": "e1"}).encode())
    assert status == 200 and json.loads(body) == {"name": "e1"}
    status, body = _req(
        server + "/api/engagements", "POST", h, json.dumps({"name": "../x"}).encode()
    )
    assert status == 400 and "error" in json.loads(body)
    status, body = _req(
        server + "/api/e/e1/upload?file=Loan%20Book.csv&tape=2026-12-31",
        "POST",
        {"X-Lekha-Token": "tok", "X-Lekha-Key": "k"},
        LOAN_BOOK.encode(),
    )
    assert status == 200 and json.loads(body)["status"] == "silver"
    assert _req(server + "/api/e/e1/exports/file?path=../manifest.json", headers=h)[0] == 404
    assert _req(server + "/api/nope", headers=h)[0] == 404
