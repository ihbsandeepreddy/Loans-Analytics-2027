"""Read a check run back, joined with the catalog and the auditors' dispositions."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from lekha import review
from lekha.checks import load_catalog
from lekha.schemas import CheckStatus, Disposition
from lekha.storage import Engagement


def _eng(e: Engagement | str | Path) -> Engagement:
    return e if isinstance(e, Engagement) else Engagement(Path(e).resolve())


def list_runs(e: Engagement | str | Path) -> list[dict[str, Any]]:
    """Every run in the Results layer, newest first: ``run_id``, ``created_at``, period."""
    e = _eng(e)
    out = []
    for d in (e.root / "results").glob("run_id=*"):
        if not (d / "check_runs.parquet").exists():
            continue
        m = {}
        if (d / "run.json").exists():
            m = json.loads((d / "run.json").read_text(encoding="utf-8"))
        if not m.get("created_at"):
            t = pq.read_table(d / "check_runs.parquet", columns=["started_at"])
            vals = [v for v in t.column(0).to_pylist() if v is not None]
            m["created_at"] = min(vals).isoformat(timespec="seconds") if vals else ""
        m["run_id"] = d.name.split("=", 1)[1]
        m["checks"] = pq.read_metadata(d / "check_runs.parquet").num_rows
        out.append(m)
    return sorted(out, key=lambda m: m["created_at"], reverse=True)


@dataclass
class RunData:
    run_id: str
    manifest: dict[str, Any]
    check_runs: pa.Table
    exceptions: pa.Table  # status / reviewer / comment filled from the review log
    specs: dict = field(default_factory=dict)

    def exceptions_df(self):
        return self.exceptions.to_pandas()


def load_run(e: Engagement | str | Path, run_id: str | None = None) -> RunData:
    """Load a run (default: the newest) with dispositions applied to its exceptions.

    An exception with no decision has status ``Open``.
    """
    e = _eng(e)
    if run_id is None:
        runs = list_runs(e)
        if not runs:
            raise FileNotFoundError(f"no check runs in {e.root / 'results'}")
        run_id = runs[0]["run_id"]
    d = e.results_dir(run_id)
    manifest = {}
    if (d / "run.json").exists():
        manifest = json.loads((d / "run.json").read_text(encoding="utf-8"))
    runs = pq.read_table(d / "check_runs.parquet")
    exc = pq.read_table(d / "exceptions.parquet")
    disp = review.latest(e)
    con = duckdb.connect()
    try:
        con.register("x", exc)
        con.register("r", disp)
        cols = [c for c in exc.column_names if c not in ("status", "reviewer", "comment")]
        sel = ", ".join(f'x."{c}"' for c in cols)
        exc = con.sql(
            f"""SELECT {sel}, coalesce(r.status, '{Disposition.OPEN.value}') AS status,
                       r.reviewer, r.comment, r.decided_at
                FROM x LEFT JOIN r ON r.check_ref = x.check_ref AND r.entity_id = x.entity_id"""
        ).to_arrow_table()
    finally:
        con.close()
    sheets = tuple(manifest.get("sheets") or ("a20", "a21"))
    ran = set(runs.column("check_ref").to_pylist())
    specs = {r: s for r, s in load_catalog(sheets=sheets).items() if r in ran}
    return RunData(run_id, manifest, runs, exc, specs)


_SEV = ("High", "Medium", "Low")


def check_table(run: RunData) -> list[dict[str, Any]]:
    """One row per check in catalog order: spec fields, run result, severity and review counts.

    ``review_status`` is *Reviewed* once every exception of a check has a decision other than
    Open; otherwise it is the run status.
    """
    by_ref: dict[str, dict[str, Any]] = {}
    for r in run.check_runs.to_pylist():
        by_ref[r["check_ref"]] = r
    counts: dict[str, dict[str, int]] = {}
    for ref, sev, st in zip(
        run.exceptions.column("check_ref").to_pylist(),
        run.exceptions.column("severity").to_pylist(),
        run.exceptions.column("status").to_pylist(),
        strict=True,
    ):
        c = counts.setdefault(ref, {"High": 0, "Medium": 0, "Low": 0, "open": 0})
        c[sev] = c.get(sev, 0) + 1
        if st == Disposition.OPEN.value:
            c["open"] += 1
    rows = []
    for ref, spec in run.specs.items():
        r = by_ref.get(ref, {})
        c = counts.get(ref, {"High": 0, "Medium": 0, "Low": 0, "open": 0})
        status = r.get("status", CheckStatus.NOT_STARTED.value)
        review_status = status
        if status == CheckStatus.EXCEPTIONS.value and c["open"] == 0:
            review_status = CheckStatus.REVIEWED.value
        raw = spec.raw
        rows.append(
            {
                "ref": ref,
                "sheet": spec.sheet,
                "group": spec.group,
                "title": spec.title,
                "procedure": raw.get("procedure", ""),
                "priority": spec.priority,
                "frequency": raw.get("frequency", ""),
                "assertions": ", ".join(raw.get("assertions") or []),
                "data_source": raw.get("data_source_raw", ""),
                "columns": ", ".join(raw.get("columns") or []),
                "automation": (spec.judgment or {}).get("automation", ""),
                "judgment_note": (spec.judgment or {}).get("note", ""),
                "run_status": status,
                "status": review_status,
                "population": r.get("population_count"),
                "exceptions": r.get("exception_count"),
                "high": c["High"],
                "medium": c["Medium"],
                "low": c["Low"],
                "open": c["open"],
                "amount_at_risk": r.get("amount_at_risk"),
                "parameters": r.get("parameters"),
                "runtime_seconds": r.get("runtime_seconds"),
                "message": r.get("message"),
            }
        )
    return rows
