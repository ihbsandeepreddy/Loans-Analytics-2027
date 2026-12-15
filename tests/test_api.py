"""lekha.api: the local JSON API behind the desktop app."""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from datetime import date
from decimal import Decimal

import pytest

pytest.importorskip("pandas")

from lekha import workflow  # noqa: E402
from lekha.api import ApiError, LocalServer, Service, jsonable, make_handler  # noqa: E402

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
    assert svc.folder(str(folder)) == {"files": ["POS Report.csv"], "exists": True}
    assert svc.folder(str(folder / "missing")) == {"files": [], "exists": False}
    outs = svc.load_folder("eng", {"folder": str(folder), "tape": "2026-12-31"}, "k1")
    assert outs[0]["report"] == "ead", outs
    # Subfolders: listed and loaded by their path under the chosen folder.
    (folder / "Jan").mkdir()
    (folder / "Jan" / "POS Report.csv").write_text(POS, encoding="utf-8")
    assert svc.folder(str(folder))["files"] == ["POS Report.csv"]
    both = ["POS Report.csv", "Jan/POS Report.csv"]
    assert svc.folder(str(folder), recursive=True)["files"] == both
    body = {"folder": str(folder), "recursive": True, "files": ["Jan/POS Report.csv"]}
    outs = svc.load_folder("eng", {**body, "tape": "2027-01-31"}, "k1")
    assert [o["file"] for o in outs] == ["Jan/POS Report.csv"], outs

    assert svc.state()["recent"] == "eng"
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
    assert out["file"].startswith("Analytics_Workbook_")
    files = {f["kind"]: f for f in svc.exports("eng")}
    xlsx = files["Analytics workbook (Excel)"]
    assert svc.export_file("eng", xlsx["path"]).is_file()
    csvs = files["Exception lists (CSV folder)"]
    assert csvs["folder"] and svc.export_file("eng", csvs["path"], folders=True).is_dir()
    with pytest.raises(ApiError):  # a folder cannot be downloaded as a file
        svc.export_file("eng", csvs["path"])
    with pytest.raises(ApiError):
        svc.export_file("eng", "../manifest.json")
    with pytest.raises(ApiError):
        svc.open_export("eng", {"path": "../manifest.json"})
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


@pytest.mark.parametrize("name", ["CON", "nul", "Com1.q3", "lpt9", "q3.", "../x", ".hidden"])
def test_engagement_names_that_are_not_folders(tmp_path, name):
    with pytest.raises(ValueError):
        workflow.create_engagement(tmp_path, name)


def test_engagement_names_that_look_close_but_are_fine(tmp_path):
    for name in ("Console Q3", "NUL-check", "com10", "ltf q3.fy27"):
        assert workflow.create_engagement(tmp_path, name).root.name == name


def test_synthetic_book_folder_is_not_an_engagement(tmp_path):
    workflow.create_engagement(tmp_path, "demo")
    book = tmp_path / "demo-synthetic-book"
    book.mkdir()
    (book / "manifest.json").write_text("{}")
    assert [p.name for p in workflow.list_engagements(tmp_path)] == ["demo"]


@pytest.fixture(autouse=True)
def _private_state_dir(tmp_path, monkeypatch):
    """Token files go to a temporary folder, never the real app-data folder."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))


@pytest.fixture
def server(tmp_path):
    from lekha.api import _write_token, token_file

    static = tmp_path / "dist"
    static.mkdir()
    (static / "index.html").write_text(
        "<html><head><title>Lekha</title></head></html>", encoding="utf-8"
    )
    svc = Service(tmp_path / "ws")
    httpd = LocalServer(("127.0.0.1", 0), None)
    port = httpd.server_address[1]
    httpd.RequestHandlerClass = make_handler(svc, "tok", static, port)
    _write_token(token_file(port), "tok")  # as serve() does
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
    assert status == 200 and b"tok" not in body  # any local user can fetch the page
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


def _raw(url: str, request: bytes) -> bytes:
    """Send a hand-written HTTP request (urllib always sends a valid Content-Length)."""
    import socket
    from urllib.parse import urlparse

    u = urlparse(url)
    with socket.create_connection((u.hostname, u.port), timeout=10) as s:
        s.sendall(request)
        out = b""
        while chunk := s.recv(65536):
            out += chunk
    return out


def test_upload_size_limit(server, monkeypatch):
    import lekha.api

    monkeypatch.setattr(lekha.api, "MAX_BODY_BYTES", 1000)
    h = {"X-Lekha-Token": "tok", "X-Lekha-Key": "k", "Content-Type": "application/json"}
    _req(server + "/api/engagements", "POST", h, json.dumps({"name": "e1"}).encode())
    url = server + "/api/e/e1/upload?file=big.csv&tape=2026-12-31"
    status, body = _req(url, "POST", h, b"x" * 1001)
    assert status == 413 and "too large" in json.loads(body)["error"]
    status, _ = _req(url, "POST", h, LOAN_BOOK.encode()[:1000])
    assert status != 413  # at the limit is allowed
    port = server.rsplit(":", 1)[1]
    for length in ("-5", "abc", str(10**12)):
        # A bad length must be refused at once, not make the server wait for the body.
        reply = _raw(
            server,
            f"POST /api/e/e1/upload?file=x.csv HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
            f"X-Lekha-Token: tok\r\nContent-Length: {length}\r\n\r\n".encode(),
        )
        assert reply.startswith(b"HTTP/1.0 413") or reply.startswith(b"HTTP/1.1 413"), reply[:80]
    # JSON calls share the same limit
    status, _ = _req(server + "/api/engagements", "POST", h, b'{"name": "' + b"a" * 2000 + b'"}')
    assert status == 413


def _start_serve(tmp_path, token: str) -> str:
    from lekha.api import serve

    urls: list[str] = []
    t = threading.Thread(
        target=serve,
        kwargs={"workspace": tmp_path / "ws2", "port": 0, "static_dir": None, "token": token,
                "ready": urls.append},
        daemon=True,
    )  # fmt: skip
    t.start()
    for _ in range(100):
        if urls:
            break
        time.sleep(0.05)
    assert urls
    return urls[0]


def test_serve_on_a_free_port(tmp_path):
    """The Electron shell starts the engine with --port 0; the Host check must use the port
    the system picked, not 0. The address handed to the browser carries the token."""
    from lekha.api import running_app, token_file

    url = _start_serve(tmp_path, "t0")
    base, _, query = url.partition("?")
    assert query == "t=t0" and not base.endswith(":0/")
    status, body = _req(base + "api/state", headers={"X-Lekha-Token": "t0"})
    assert status == 200 and json.loads(body)["engagements"] == []
    port = int(base.rstrip("/").rsplit(":", 1)[1])
    assert token_file(port).read_text() == "t0"
    assert running_app(port) == (str(tmp_path / "ws2"), "t0")


def test_running_app(server, tmp_path):
    from lekha.api import running_app, token_file

    port = int(server.rsplit(":", 1)[1])
    assert running_app(port) == (str(tmp_path / "ws"), "tok")
    token_file(port).write_text("stale")  # a token file left by an app that has stopped
    assert running_app(port) is None


def test_running_app_when_nothing_listens():
    import socket

    from lekha.api import _write_token, running_app, token_file

    with socket.socket() as s:  # a port that was free a moment ago
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    assert running_app(port) is None
    _write_token(token_file(port), "old")
    assert running_app(port) is None


def test_second_launch_reopens_running_app(server, tmp_path, monkeypatch, capsys):
    import webbrowser

    from lekha.cli import main

    opened: list[str] = []
    monkeypatch.setattr(webbrowser, "open", opened.append)
    port = server.rsplit(":", 1)[1]
    # same workspace: no second server, the browser opens the running one with its token
    assert main(["desktop", "--port", port, "--workspace", str(tmp_path / "ws")]) == 0
    assert opened == [f"http://127.0.0.1:{port}/?t=tok"]
    # another workspace on that port: refuse, and say which port to try
    assert main(["desktop", "--port", port, "--workspace", str(tmp_path / "other")]) == 2
    assert len(opened) == 1
    assert f"--port {int(port) + 1}" in capsys.readouterr().out


def test_second_launch_when_port_is_another_program(monkeypatch, capsys):
    import socket

    from lekha.cli import main

    with socket.socket() as s:  # something that is not Lekha holds the port
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        assert main(["desktop", "--no-browser", "--port", str(port)]) == 2
    assert "Another program uses that port" in capsys.readouterr().out


def test_open_export_opens_the_file_on_this_computer(tmp_path, monkeypatch):
    import subprocess

    svc = Service(tmp_path)
    svc.create("eng")
    out = tmp_path / "eng" / "exports" / "run_id=r1"
    out.mkdir(parents=True)
    (out / "summary_x.pdf").write_bytes(b"%PDF-1.4")
    calls = []
    monkeypatch.setattr(os, "startfile", lambda p: calls.append(("open", p)), raising=False)
    monkeypatch.setattr(subprocess, "Popen", lambda args: calls.append(("popen", args)))
    assert svc.open_export("eng", {"path": "run_id=r1/summary_x.pdf"})["opened"] == "summary_x.pdf"
    assert svc.open_export("eng", {"path": "run_id=r1/summary_x.pdf", "reveal": True})["reveal"]
    assert len(calls) == 2 and "summary_x.pdf" in str(calls[0][1])
    # Reveal selects the file (Windows, macOS) or opens its folder (Linux: xdg-open).
    assert "run_id=r1" in str(calls[1][1])


def test_missing_pii_key_message_says_what_to_do():
    o = workflow.LoadOutcome(
        "CIF Master.xlsx",
        error="PiiKeyMissing: Customer Master has PII columns; set LEKHA_PII_KEY to standardise",
    )
    out = Service._outcome(o)
    assert out["needs_key"] and "LEKHA_PII_KEY" not in out["error"]
    assert out["error"].startswith("Customer Master holds personal data")
