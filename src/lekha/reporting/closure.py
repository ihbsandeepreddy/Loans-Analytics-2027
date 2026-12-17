"""A27 Limited Review Closure Deliverables Checklist, filled from a check run.

The rows and columns follow sheet A27 of the audit-program workbook. Each cell is ``P``
(done) or ``O`` (open), as in the workbook. The run fills what analytics can evidence:

* **Working Paper** - ``P`` once the run's Excel working papers have been exported.
* **Data Status** - ``P`` when every check in scope had its data (none *Not run*).
* **Analytics** - ``P`` when every check in scope ran (none failed or not run) and every
  exception has a review decision (none Open). ``N/A`` for areas loan analytics does not
  cover; the auditor completes those rows.
* **Ind AS**, **TOC & TOD**, **Sample Docs** - always ``O``: the auditor signs these off.
* **Status** - the workbook's rule: ``P`` only when Working Paper, Analytics, Ind AS,
  TOC & TOD and Sample Docs are all ``P`` (``N/A`` counts as done for Analytics).

Which A20/A21 groups evidence which area is set in :data:`A27_AREAS`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lekha.reporting.results import RunData, check_table
from lekha.schemas import CheckStatus

COLUMNS = (
    ("Sl No.", "sl"),
    ("Particulars", "particulars"),
    ("Working Paper", "working_paper"),
    ("Data Status", "data_status"),
    ("Analytics", "analytics"),
    ("Ind AS", "ind_as"),
    ("TOC & TOD", "toc_tod"),
    ("Sample Docs", "sample_docs"),
    ("Status", "status"),
    ("Lead Team", "lead_team"),
    ("Teams Link", "teams_link"),
)


@dataclass(frozen=True)
class Area:
    particulars: str
    groups: tuple[str, ...] = ()  # A20/A21 group codes (ref prefixes); () = outside analytics
    all_checks: bool = False  # the area covers every check in the run
    basis: str = ""


# Particulars as written in sheet A27 (workbook spelling kept so rows match the template).
A27_AREAS: tuple[Area, ...] = (
    Area("Opening Balance", ("CR", "RR"), basis="Loan book completeness and GL tie-outs"),
    Area(
        "Variance Analysis",
        ("CT", "BR", "PB", "SA", "FN", "IP"),
        basis="Cut-off, trends, portfolio behaviour, substantive models, fraud and insider risk",
    ),
    Area(
        "Limited review Working paper",
        ("DCI", "DL", "AC", "NP", "EC", "DT", "RE", "RG"),
        basis="Data integrity, disbursals, accuracy, NPA, ECL model, transfers, recoveries "
        "and RBI regulatory checks",
    ),
    Area("Revenue", ("II", "EI"), basis="Interest income recompute, yield and EIR checks"),
    Area("Other Income", ("CL",), basis="Charges and collections checks"),
    Area("Employee Benefit Expenses"),
    Area("Employee Incentives"),
    Area("Depreciation"),
    Area("Other expenses"),
    Area("GST"),
    Area("Direct Tax"),
    Area("Cash & Cash Equalent "),
    Area("FRT Schedule"),
    Area("Financial Results", ("DS",), basis="Disclosure and risk-based sampling analytics"),
    Area("Limited Review Report"),
    Area(
        "Issue Tracker with responses - All Areas",
        all_checks=True,
        basis="Every exception has a review decision",
    ),
    Area("Manangement representation letter"),
    Area("Group Referal Instructions"),
    Area("ACM Presentations"),
)

_NOT_RUN = {CheckStatus.NOT_RUN.value, CheckStatus.NOT_STARTED.value}
_BAD = _NOT_RUN | {CheckStatus.FAILED.value}


def _code(ref: str) -> str:
    return ref.split("-", 1)[0]


def has_working_papers(root: Path, run_id: str) -> bool:
    d = root / "exports" / f"run_id={run_id}"
    return any(d.glob("Analytics_Workbook_*.xlsx")) or any(d.glob("working_papers_*.xlsx"))


def closure_checklist(run: RunData, working_papers: bool) -> list[dict[str, Any]]:
    """One dict per A27 row with ``P`` / ``O`` / ``N/A`` cells and a ``basis`` note."""
    checks = check_table(run)
    rows = []
    for i, area in enumerate(A27_AREAS, start=1):
        scope = [
            c for c in checks if area.all_checks or (area.groups and _code(c["ref"]) in area.groups)
        ]
        row: dict[str, Any] = {
            "sl": i,
            "particulars": area.particulars.strip(),
            "ind_as": "O",
            "toc_tod": "O",
            "sample_docs": "O",
            "lead_team": None,
            "teams_link": None,
        }
        if not (area.groups or area.all_checks):
            row.update(working_paper="O", data_status="O", analytics="N/A")
            row["basis"] = "Outside loan analytics; the auditor completes this row"
            row["checks"] = 0
            row["open"] = 0
        else:
            not_run = [c["ref"] for c in scope if c["run_status"] in _NOT_RUN]
            bad = [c["ref"] for c in scope if c["run_status"] in _BAD]
            open_ = sum(int(c["open"] or 0) for c in scope)
            row["working_paper"] = "P" if working_papers and scope else "O"
            row["data_status"] = "P" if scope and not not_run else "O"
            row["analytics"] = "P" if scope and not bad and open_ == 0 else "O"
            note = [area.basis, f"{len(scope)} checks"]
            if not_run:
                note.append(
                    f"not run: {', '.join(not_run[:6])}{' ...' if len(not_run) > 6 else ''}"
                )
            failed = [r for r in bad if r not in not_run]
            if failed:
                note.append(f"failed: {', '.join(failed[:6])}")
            if open_:
                note.append(f"{open_:,} exceptions open")
            row["basis"] = "; ".join(note)
            row["checks"] = len(scope)
            row["open"] = open_
        done = (
            row["working_paper"] == "P"
            and row["analytics"] in ("P", "N/A")
            and row["ind_as"] == row["toc_tod"] == row["sample_docs"] == "P"
        )
        row["status"] = "P" if done else "O"
        rows.append(row)
    return rows
