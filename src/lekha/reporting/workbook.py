"""The analytics workbook: one Excel file per export, plus CSVs for the full exception lists.

Written once to ``exports/run_id=<run>/Analytics_Workbook_<stamp>.xlsx``, with a sibling
folder ``Analytics_Workbook_<stamp>_csv/`` holding every exception list in full (an Excel
sheet stops at about 10 lakh rows; a client book can produce more). Sheets, in order:

1. **How to use** - what each sheet is for, with links, the colour key and the settings.
2. **Summary** - headline numbers, exceptions by analytic group and severity, by product
   and by branch, with charts.
3. **Analytics lead sheet** - every analytic in the order of the audit process: what it
   tests, its status, population, exceptions by severity, amount at risk, the parameters
   used and links to its exceptions (sheet and CSV).
4. **Exception register** - every exception in plain words: the finding, the record (by its
   standard column name), the loan's terms and the review decision.
5. **LAN-wise exceptions** - one row per LAN with every analytic that flagged it.
6. **Customer risk profile** - the top-N customers by a traceable risk score.
7. **TOC-TOD sample** - the N-LAN sample with the basis and risk rating of each pick.
8. **Trend analysis** - periods as columns, attributes as rows, with Excel formulas for
   ratios, period-on-period variance, the POS roll-forward and the income test.
9. **Control totals** / **Data profile** - row counts and totals per file, and a
   column-by-column profile (filled, missing, distinct, min, max, total).
10. **Exc - <report>** - one sheet per client report that produced exceptions, with each
    analytic's own detail fields. A long list is capped in Excel; its CSV holds it all.

Formatting follows the audit-program master file: Aptos Narrow, navy headers, light-blue
group rows, yellow input cells with blue text for the auditor, no gridlines, a working-paper
header block on every sheet, text columns 45 wide and the rest 15, wrap on headers only.
"""

from __future__ import annotations

import csv
import json
import re
import textwrap
import uuid
from collections.abc import Iterable, Iterator
from copy import copy
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.axis import ChartLines
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from lekha.dictionary import load_dictionary
from lekha.reporting import insights
from lekha.reporting.results import RunData, _eng, check_table, load_run
from lekha.settings import load_settings, periods
from lekha.storage import Engagement, Manifest
from lekha.storage.parquet import LayerWriteError
from lekha.types import sql_str

EXCEL_MAX_ROWS = 1_048_576
#: A client report gets its own exceptions sheet from this many exceptions.
OWN_SHEET_FROM = 500

# --- house style (from the audit-program master file) -----------------------------------
FONT = "Aptos Narrow"
NAVY = "1F3864"
_F = Font(name=FONT, size=11)
_F_BOLD = Font(name=FONT, size=11, bold=True)
_F_HEAD = Font(name=FONT, size=11, bold=True, color="FFFFFF")
_F_TITLE = Font(name=FONT, size=14, bold=True, color="FFFFFF")
_F_SECTION = Font(name=FONT, size=11, bold=True, color=NAVY)
_F_INPUT = Font(name=FONT, size=11, color="0000FF")
_F_NOTE = Font(name=FONT, size=10, italic=True, color="595959")
_F_LINK = Font(name=FONT, size=11, color="0563C1", underline="single")
_FILL_HEAD = PatternFill("solid", fgColor=NAVY)
_FILL_GROUP = PatternFill("solid", fgColor="DDEBF7")
_FILL_SECTION = PatternFill("solid", fgColor="D9E1F2")
_FILL_LABEL = PatternFill("solid", fgColor="F2F2F2")
_FILL_INPUT = PatternFill("solid", fgColor="FFF2CC")
_FILL_SEV = {
    "High": PatternFill("solid", fgColor="F8CBAD"),
    "Medium": PatternFill("solid", fgColor="FFE699"),
    "Low": PatternFill("solid", fgColor="E2EFDA"),
}
_FILL_STATUS = {
    "Run, exceptions to review": PatternFill("solid", fgColor="FCE4D6"),
    "Run failed": PatternFill("solid", fgColor="F8CBAD"),
    "Reviewed": PatternFill("solid", fgColor="E2EFDA"),
    "Run, no exceptions": PatternFill("solid", fgColor="E2EFDA"),
    "Not run, data not received": PatternFill("solid", fgColor="EDEDED"),
}
_THIN = Side(style="thin", color="BFBFBF")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_WRAP = Alignment(wrap_text=True, vertical="center")
_TOP = Alignment(vertical="top")
TEXT_WIDTH, OTHER_WIDTH = 45, 15
#: Indian digit grouping (12,34,56,789.00).
INR = "[>=10000000]##\\,##\\,##\\,##0.00;[>=100000]##\\,##\\,##0.00;##,##0.00"
_FMT = {
    "amount": INR,
    "int": "#,##0",
    "num": "#,##0.00",
    "pct": "0.00",
    "date": "dd-mmm-yyyy",
}
HEADER_ROWS = 8  # the working-paper block above every table


@dataclass(frozen=True)
class Col:
    header: str
    key: str
    kind: str = "code"  # text | code | amount | int | num | pct | date | link

    @property
    def width(self) -> int:
        return TEXT_WIDTH if self.kind == "text" else OTHER_WIDTH


@dataclass
class Ctx:
    engagement: str
    period: str
    run_id: str
    run_at: str
    as_on: date | None
    csv_dir: Path
    csv_rel: str
    cap: int


# --- cells ---------------------------------------------------------------------------------


def _clean(v: Any) -> Any:
    if v is None:
        return None
    if type(v).__module__.startswith(("numpy", "pandas")):
        if pd.isna(v):
            return None
        if isinstance(v, pd.Timestamp):
            v = v.to_pydatetime()
            return v.date() if v.time() == datetime.min.time() else v
        if hasattr(v, "item"):
            v = v.item()
    if isinstance(v, dict | list):
        v = json.dumps(v, default=str)
    if isinstance(v, str):
        v = ILLEGAL_CHARACTERS_RE.sub("", v)
    if isinstance(v, float) and v != v:  # NaN
        return None
    return v


_STYLES: dict[tuple, Any] = {}


def _cell(ws, v, font=_F, fill=None, fmt=None, align=None, border=None, formula=False):
    """A cell holding ``v``. Text from client files and reviewers is never a formula;
    ``formula=True`` is for this module's own formulas."""
    v = _clean(v)
    c = WriteOnlyCell(ws, value=v)
    if isinstance(v, str) and v.startswith("=") and not formula:
        c.data_type = "s"
    # Registering a style with the workbook is slow; do it once per combination.
    key = (id(ws.parent), id(font), id(fill), fmt, id(align), id(border))
    cached = _STYLES.get(key)
    if cached is not None:
        c._style = copy(cached)
        return c
    c.font = font
    if fill is not None:
        c.fill = fill
    if fmt:
        c.number_format = fmt
    if align is not None:
        c.alignment = align
    if border is not None:
        c.border = border
    _STYLES[key] = copy(c._style)
    return c


def _link(ws, target: str, text: str, external: bool = False):
    t = target.replace('"', "'")
    ref = t if external else f"#{t}"
    return _cell(
        ws, f'=HYPERLINK("{ref}","{text.replace(chr(34), chr(39))}")', _F_LINK, formula=True
    )


def _sheet_ref(title: str, cell: str = "A1") -> str:
    return "'" + title.replace("'", "''") + "'!" + cell


def _value_cell(ws, col: Col, v: Any, fill=None):
    if col.kind in ("amount", "num", "pct") and isinstance(v, str):
        try:
            v = Decimal(v)
        except ArithmeticError:
            pass
    if isinstance(v, Decimal) and col.kind == "int":
        v = int(v)
    fmt = _FMT.get(col.kind)
    if isinstance(v, datetime):
        v = v.replace(tzinfo=None)
    if isinstance(v, date) and not fmt:
        fmt = _FMT["date"]
    if col.key == "severity" and fill is None:
        fill = _FILL_SEV.get(v)
    if col.key in ("status", "run_status") and fill is None:
        fill = _FILL_STATUS.get(v)
    if col.key == "risk_rating" and fill is None:
        fill = _FILL_SEV.get(v)
    return _cell(ws, v, fill=fill, fmt=fmt, align=_TOP, border=_BORDER)


# --- sheets --------------------------------------------------------------------------------


class Sheet:
    """A write-only sheet with the working-paper header block and one main table."""

    def __init__(
        self,
        wb: Workbook,
        title: str,
        ref: str,
        objective: str,
        cols,
        ctx: Ctx,
        widths: list[int] | None = None,
        freeze_col: str = "A",
    ):
        self.ws = wb.create_sheet(title)
        self.title = title
        self.cols = list(cols)
        self.ctx = ctx
        ws = self.ws
        ws.sheet_view.showGridLines = False
        ws.sheet_view.zoomScale = 90
        ws_widths = widths or [c.width for c in self.cols]
        for i, w in enumerate(ws_widths):
            ws.column_dimensions[get_column_letter(i + 1)].width = w
        ws.freeze_panes = f"{freeze_col}{HEADER_ROWS + 2}" if self.cols else None
        n = max(len(ws_widths), 4)
        ws.append(
            [_cell(ws, title, _F_TITLE, _FILL_HEAD)]
            + [_cell(ws, None, fill=_FILL_HEAD) for _ in range(n - 1)]
        )
        info = (
            ("Client / engagement", ctx.engagement, False),
            ("Period", ctx.period, False),
            ("WP reference", f"{ref} · run {ctx.run_id[:8]} · {ctx.run_at}", False),
            ("Prepared by / date", None, True),
            ("Reviewed by / date", None, True),
            ("Objective", objective, False),
        )
        for label, v, inp in info:
            ws.append(
                [
                    _cell(ws, label, _F_BOLD, _FILL_LABEL, border=_BORDER),
                    _cell(
                        ws,
                        v,
                        _F_INPUT if inp else _F_BOLD,
                        _FILL_INPUT if inp else None,
                        border=_BORDER if inp else None,
                    ),
                ]
            )
        ws.append([])
        self.row = HEADER_ROWS  # rows written so far
        if self.cols:
            self.header()

    def header(self, cols=None) -> None:
        cols = cols or self.cols
        self.ws.append(
            [
                _cell(self.ws, c.header, _F_HEAD, _FILL_HEAD, align=_WRAP, border=_BORDER)
                for c in cols
            ]
        )
        self.row += 1
        self.header_row = self.row

    def append(self, cells: list) -> None:
        self.ws.append(cells)
        self.row += 1

    def record(self, rec: dict, fills: dict | None = None) -> None:
        self.append(
            [_value_cell(self.ws, c, rec.get(c.key), (fills or {}).get(c.key)) for c in self.cols]
        )

    def note(self, text: str) -> None:
        self.append([_cell(self.ws, text, _F_NOTE)])

    def section(self, text: str, width: int | None = None) -> None:
        n = width or max(len(self.cols), 2)
        self.append(
            [_cell(self.ws, text, _F_SECTION, _FILL_SECTION)]
            + [_cell(self.ws, None, fill=_FILL_SECTION) for _ in range(n - 1)]
        )

    def group(self, text: str) -> None:
        self.append(
            [_cell(self.ws, text, _F_BOLD, _FILL_GROUP, border=_BORDER)]
            + [_cell(self.ws, None, fill=_FILL_GROUP, border=_BORDER) for _ in self.cols[1:]]
        )

    def filter(self) -> None:
        if self.cols and self.row > self.header_row:
            last = get_column_letter(len(self.cols))
            self.ws.auto_filter.ref = f"A{self.header_row}:{last}{self.row}"


# --- data helpers --------------------------------------------------------------------------


def _batches(con: duckdb.DuckDBPyConnection, q: str, size: int = 50_000) -> Iterator[dict]:
    reader = con.sql(q).to_arrow_reader(size)
    for b in reader:
        yield from b.to_pylist()


class _CsvOut:
    def __init__(self, path: Path, cols: list[Col]):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.f = path.open("w", newline="", encoding="utf-8-sig")
        self.w = csv.writer(self.f)
        self.keys = [c.key for c in cols]
        self.w.writerow([c.header for c in cols])
        self.rows = 0

    def write(self, rec: dict) -> None:
        self.w.writerow(["" if rec.get(k) is None else rec.get(k) for k in self.keys])
        self.rows += 1

    def close(self) -> None:
        self.f.close()


def _safe_title(name: str, used: set[str]) -> str:
    bad = "[]:*?/\\"
    t = "".join("-" if ch in bad else ch for ch in name)[:31]
    base, n = t, 2
    while t.lower() in used:
        t = f"{base[:27]} ({n})"
        n += 1
    used.add(t.lower())
    return t


def _file_slug(name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name).strip("_")


# --- the workbook --------------------------------------------------------------------------


def write_working_papers(
    engagement: Engagement | str | Path,
    run_id: str | None = None,
    out: Path | None = None,
    max_rows: int | None = None,
) -> Path:
    """Write the analytics workbook for a run (default: the newest) and its CSV folder;
    return the workbook's path. Exports are new each time; nothing is overwritten."""
    e = _eng(engagement)
    run = load_run(e, run_id)
    st = load_settings(e)
    if out is None:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
        out = e.root / "exports" / f"run_id={run.run_id}" / f"Analytics_Workbook_{stamp}.xlsx"
    out = Path(out)
    if out.exists():
        raise LayerWriteError(f"{out} already exists; exports are written once")
    out.parent.mkdir(parents=True, exist_ok=True)
    cap = min(max_rows or st["outputs"]["excel_rows_per_sheet"], EXCEL_MAX_ROWS - HEADER_ROWS - 4)
    m = run.manifest
    as_on = date.fromisoformat(m["as_on_date"]) if m.get("as_on_date") else None
    csv_dir = out.with_name(out.stem + "_csv")
    ctx = Ctx(
        engagement=str(m.get("engagement") or e.root.name),
        period=f"{m.get('period_start')} to {m.get('period_end')}",
        run_id=run.run_id,
        run_at=str(m.get("created_at") or "")[:16].replace("T", " "),
        as_on=as_on,
        csv_dir=csv_dir,
        csv_rel=csv_dir.name,
        cap=cap,
    )
    from lekha.reporting.portfolio import connect

    con = connect(e)
    try:
        _build(out, e, run, st, ctx, con)
    finally:
        con.close()
    return out


def _build(out: Path, e: Engagement, run: RunData, st: dict, ctx: Ctx, con) -> None:
    rows = check_table(run)
    order = [r["ref"] for r in rows]
    insights.install_profiles(e, con, ctx.as_on, st["outputs"]["show_customer_names"])
    insights.install_exceptions(con, run.exceptions)
    insights.lan_scores(con, st["scoring"])
    con.execute(
        "CREATE OR REPLACE TEMP TABLE _checks AS SELECT * FROM (VALUES "
        + ", ".join(
            f"({sql_str(r['ref'])}, {sql_str(r['title'])}, {i}, {sql_str(r['group'] or '')})"
            for i, r in enumerate(rows)
        )
        + ") t(ref, title, ord, grp)"
        if rows
        else "CREATE OR REPLACE TEMP TABLE _checks "
        "(ref VARCHAR, title VARCHAR, ord INT, grp VARCHAR)"
    ).fetchall()
    files = {r.load_id: r.source_name for r in Manifest.read(e).loads}
    d = load_dictionary()
    report_name = {r.slug: r.name for r in d.reports}

    wb = Workbook(write_only=True)
    _STYLES.clear()
    used: set[str] = set()
    titles = {
        k: _safe_title(v, used)
        for k, v in (
            ("howto", "How to use"),
            ("summary", "Summary"),
            ("charts", "Charts - MIS and risk"),
            ("materiality", "Materiality"),
            ("observations", "Draft observations"),
            ("lead", "Analytics lead sheet"),
            ("register", "Exception register"),
            ("lanwise", "LAN-wise exceptions"),
            ("customers", "Customer risk profile"),
            ("sample", "TOC-TOD sample"),
            ("trend", "Trend analysis"),
            ("schedules", "RBI and Ind AS schedules"),
            ("totals", "Control totals"),
            ("profile", "Data profile"),
            ("signoff", "Review and sign-off"),
        )
    }
    by_report = [
        (r[0], r[1])
        for r in con.execute(
            "SELECT source_report, count(*), min(c.ord) FROM _x "
            "LEFT JOIN _checks c ON c.ref = _x.check_ref GROUP BY 1 ORDER BY 3, 1"
        ).fetchall()
        if r[0]
    ]
    reports_with_exc = [s for s, _ in by_report]
    # Analytics share the register; a report gets its own sheet only when its list is long
    # enough that filtering the register is no longer practical (feedback point 12).
    own = st["outputs"].get("own_sheet_from", OWN_SHEET_FROM)
    rep_title = {
        s: _safe_title(f"Exc - {report_name.get(s, s)}", used) for s, n in by_report if n >= own
    }

    _howto(wb, titles, rep_title, report_name, ctx, st, reports_with_exc)
    tapes = [r[0] for r in con.execute("SELECT tape FROM v_tapes ORDER BY 1").fetchall()]
    trend = insights.trend_table(con, periods(e, tapes))
    _summary(wb, titles["summary"], ctx, con, rows, trend, st)
    from lekha import signoff
    from lekha.reporting.observations import draft, materiality

    _charts(wb, titles["charts"], ctx, con, run)
    mat = materiality(e, st, ctx.as_on)
    so = signoff.state(e, run.run_id)
    _materiality(wb, titles["materiality"], ctx, mat)
    _observations(wb, titles["observations"], ctx, draft(run, mat), titles["register"])
    _lead(wb, titles["lead"], ctx, rows, con, rep_title, titles["register"], so)
    _register(wb, titles["register"], ctx, con, files)
    _lanwise(wb, titles["lanwise"], ctx, con)
    _customers(wb, titles["customers"], ctx, con, st)
    _sample(wb, titles["sample"], ctx, con, st, order)
    _trend(wb, titles["trend"], ctx, st, trend)
    _schedules(wb, titles["schedules"], ctx, con, st)
    _totals(wb, titles["totals"], ctx, e)
    _profile(wb, titles["profile"], ctx, e, con)
    _signoff_sheet(wb, titles["signoff"], ctx, e, rows, so)
    for slug in reports_with_exc:
        _report_sheet(wb, rep_title.get(slug), ctx, con, slug, report_name.get(slug, slug), files)
    wb.save(out)


# --- 1. How to use -----------------------------------------------------------------------


def _howto(wb, titles, rep_title, report_name, ctx: Ctx, st: dict, reports) -> None:
    s = Sheet(
        wb,
        titles["howto"],
        "AW-00",
        "How this workbook is organised and how to use it.",
        [],
        ctx,
        widths=[34, 95, 22],
    )
    ws = s.ws
    s.section("What this workbook is", 3)
    for t in (
        "The output of one analytics run over the client's loan data: every analytic in the "
        "order of the audit process, what it found, and the analyses built on the findings.",
        "Every number traces back to a client file: the Control totals sheet lists each file "
        "read (rows and amount totals), and every exception names its source file and row.",
        "Full exception lists are also saved as CSV files in the folder "
        f"'{ctx.csv_rel}' beside this workbook. Excel sheets stop at {ctx.cap:,} rows; the "
        "CSV files have every row (Excel cannot open more than about 10 lakh rows a sheet).",
    ):
        s.append([_cell(ws, "", _F), _cell(ws, t, _F, align=_WRAP)])
    s.append([])
    s.section("Sheets", 3)
    s.append(
        [_cell(ws, h, _F_HEAD, _FILL_HEAD, border=_BORDER) for h in ("Sheet", "Use it to", "Go to")]
    )
    sheet_help = (
        (
            "summary",
            "See the headline numbers: files, analytics run, exceptions by group, "
            "severity, product and branch, with charts.",
        ),
        (
            "charts",
            "See the portfolio at a glance in charts: management MIS (book, product mix, "
            "disbursements, collection efficiency, yield, ticket, ROI and tenure mix, "
            "branches) and audit risk (DPD, stages, NPA trend, vintages, dealers, "
            "exceptions by group, branch and product). Each chart has its data beside it.",
        ),
        (
            "materiality",
            "See overall, performance and clearly-trivial materiality (SA 320) and the "
            "benchmark they come from; the draft observations are ranked against them.",
        ),
        (
            "observations",
            "Start the limited-review points: one draft per analytic that still matters "
            "after review (criteria, condition, effect, recommendation). Edit before use; "
            "fill cause and management response in the yellow columns.",
        ),
        (
            "lead",
            "Work through the analytics in process order: status, population, "
            "exceptions, amount at risk, parameters used; jump to each analytic's "
            "exceptions. Filter the Status column for what is left to review.",
        ),
        (
            "register",
            "Read every exception in plain words: the finding, the record, the "
            "loan's terms and the review decision. Filter Analytic ref or Severity.",
        ),
        ("lanwise", "See each LAN once, with every analytic that flagged it and its risk score."),
        (
            "customers",
            f"Review the top {st['outputs']['risk_customers']} customers by risk "
            "score; every point of the score is shown.",
        ),
        (
            "sample",
            f"Use the {st['outputs']['sample_size']}-LAN sample for tests of control "
            "and detail; each LAN has its risk rating and the reason it was picked. "
            "Record results in the yellow columns.",
        ),
        (
            "trend",
            "Compare periods side by side: portfolio, flows and ratios, period-on-"
            "period variance, the POS roll-forward and the income test (formulas).",
        ),
        (
            "schedules",
            "Agree the RBI and Ind AS notes: IRACP vs Ind AS 109 provisions and the "
            "impairment reserve, the NPA movement, the Ind AS 107 stage movement, loans by "
            "security and the concentration tables, all recomputed from the tapes.",
        ),
        (
            "totals",
            "Cross-check each file's rows and amount totals with the client's own "
            "reports and the GL.",
        ),
        (
            "signoff",
            "See who prepared and reviewed each analytic, the review notes raised and "
            "cleared, and the engagement's audit trail.",
        ),
        (
            "profile",
            "Get a bird's-eye view of every column of every file: filled, missing, "
            "distinct values, ranges and totals, to take comfort on completeness.",
        ),
    )
    for k, text in sheet_help:
        s.append(
            [
                _cell(ws, titles[k], _F_BOLD, border=_BORDER),
                _cell(ws, text, align=_WRAP, border=_BORDER),
                _link(ws, _sheet_ref(titles[k]), "Open"),
            ]
        )
    for slug, t in rep_title.items():
        s.append(
            [
                _cell(ws, t, _F_BOLD, border=_BORDER),
                _cell(
                    ws,
                    f"Exceptions found in the {report_name.get(slug, slug)} file(s), "
                    "with each analytic's own detail fields. Filter 'Analytic ref'.",
                    align=_WRAP,
                    border=_BORDER,
                ),
                _link(ws, _sheet_ref(t), "Open"),
            ]
        )
    s.append([])
    s.section(f"Full exception lists (CSV, in the folder '{ctx.csv_rel}')", 3)
    csvs = [
        ("exception_register.csv", "Every exception (the Exception register, uncapped)"),
        ("lan_wise_exceptions.csv", "One row per LAN flagged"),
    ]
    csvs += [
        (
            f"{_file_slug(r)}.csv",
            f"Exceptions in the {report_name.get(r, r)} file(s), "
            "with each analytic's own detail fields",
        )
        for r in reports
    ]
    for name, text in csvs:
        s.append(
            [
                _cell(ws, name, _F_BOLD, border=_BORDER),
                _cell(ws, text, align=_WRAP, border=_BORDER),
                _link(ws, f"{ctx.csv_rel}/{name}", "Open", external=True),
            ]
        )
    s.append([])
    s.section("Colour key", 3)
    for label, font, fill, text in (
        ("Header", _F_HEAD, _FILL_HEAD, "Column headings"),
        ("Group", _F_BOLD, _FILL_GROUP, "Analytic group (process step)"),
        (
            "Input",
            _F_INPUT,
            _FILL_INPUT,
            "For the auditor to fill in (prepared / reviewed by, test results)",
        ),
        ("High", _F, _FILL_SEV["High"], "High severity / high risk"),
        ("Medium", _F, _FILL_SEV["Medium"], "Medium severity / medium risk"),
        ("Low", _F, _FILL_SEV["Low"], "Low severity, or reviewed / no exceptions"),
    ):
        s.append([_cell(ws, label, font, fill, border=_BORDER), _cell(ws, text, align=_WRAP)])
    s.append([])
    s.section("Settings used for this workbook", 3)
    o, sc = st["outputs"], st["scoring"]
    for label, v in (
        ("High-risk customers profiled", o["risk_customers"]),
        ("TOC/TOD sample size", o["sample_size"]),
        ("Customer names shown", "Yes" if o["show_customer_names"] else "No"),
        ("Rows per Excel sheet", o["excel_rows_per_sheet"]),
        (
            "Risk points per exception",
            ", ".join(f"{k} {v}" for k, v in sc["severity_points"].items()),
        ),
        (
            "Other risk points",
            f"{sc['analytic_points']} per analytic flagged; "
            f"{sc['amount_points_per_lakh']} per lakh at risk (max "
            f"{sc['amount_points_cap']}); {sc['npa_points']} if NPA; "
            f"{sc['dpd_points_per_30']} per 30 DPD",
        ),
        ("Periods", st["periods"]["mode"]),
        (
            "Parameters changed from the defaults",
            ", ".join(f"{k} = {v}" for k, v in st["params"].items()) or "None",
        ),
    ):
        s.append(
            [
                _cell(ws, label, _F_BOLD, _FILL_LABEL, border=_BORDER),
                _cell(ws, v, align=_WRAP, border=_BORDER),
            ]
        )


# --- 2. Summary ----------------------------------------------------------------------------


def _summary(wb, title, ctx: Ctx, con, rows, trend, st) -> None:
    s = Sheet(
        wb,
        title,
        "AW-01",
        "Headline results of the run.",
        [],
        ctx,
        widths=[45, 15, 15, 15, 20, 15, 4],
    )
    ws = s.ws
    one = lambda q: con.execute(q).fetchall()[0][0]  # noqa: E731
    ran = [r for r in rows if r["run_status"] not in ("Not run, data not received",)]
    k = [
        ("Analytics in scope", len(rows)),
        ("Analytics run", len(ran)),
        ("Analytics with exceptions", sum(1 for r in rows if r["exceptions"])),
        ("Exceptions", one("SELECT count(*) FROM _x")),
        ("High severity", one("SELECT count(*) FROM _x WHERE severity = 'High'")),
        ("Open (not yet reviewed)", one("SELECT count(*) FROM _x WHERE status = 'Open'")),
        ("LANs flagged", one("SELECT count(DISTINCT lan_key) FROM _x")),
        (
            "Customers flagged",
            one("SELECT count(DISTINCT customer_id) FROM _lan_risk WHERE exceptions > 0"),
        ),
    ]
    s.section("Headline numbers", 2)
    for label, v in k:
        s.append(
            [
                _cell(ws, label, _F_BOLD, _FILL_LABEL, border=_BORDER),
                _cell(ws, v, fmt=_FMT["int"], border=_BORDER),
            ]
        )
    s.append([])
    s.section("Key observations (from the trends and the exceptions; check before relying)", 6)
    by_group = con.execute(
        """SELECT coalesce(c.grp, 'Other'), count(*), count(*) FILTER (WHERE severity='High')
           FROM _x x LEFT JOIN _checks c ON c.ref = x.check_ref GROUP BY 1"""
    ).fetchall()
    threshold = float(st["params"].get("swing_threshold_pct") or 20)
    for i, text in enumerate(insights.observations(trend, by_group, threshold), 1):
        # A write-only sheet cannot merge cells, so a long observation runs on over rows.
        for j, part in enumerate(textwrap.wrap(f"{i}. {text}", 120)):
            s.append([_cell(ws, part if not j else "    " + part, align=Alignment(vertical="top"))])
    s.append([])
    s.section("Exceptions by analytic group and severity", 6)
    head = ["Group", "Analytics", "High", "Medium", "Low", "Total"]
    s.append([_cell(ws, h, _F_HEAD, _FILL_HEAD, align=_WRAP, border=_BORDER) for h in head])
    first = s.row + 1
    grp = con.execute(
        """SELECT coalesce(c.grp, 'Other') AS g, count(DISTINCT x.check_ref),
                  count(*) FILTER (WHERE severity='High'),
                  count(*) FILTER (WHERE severity='Medium'),
                  count(*) FILTER (WHERE severity='Low'), min(c.ord)
           FROM _x x LEFT JOIN _checks c ON c.ref = x.check_ref GROUP BY 1 ORDER BY 6"""
    ).fetchall()
    for g, n, h, m_, lo, _ in grp:
        r = s.row + 1
        s.append(
            [_cell(ws, g, border=_BORDER)]
            + [_cell(ws, v, fmt=_FMT["int"], border=_BORDER) for v in (n, h, m_, lo)]
            + [
                _cell(
                    ws, f"=SUM(C{r}:E{r})", _F_BOLD, fmt=_FMT["int"], border=_BORDER, formula=True
                )
            ]
        )
    last = s.row
    if grp:
        s.append(
            [_cell(ws, "Total", _F_BOLD, _FILL_GROUP, border=_BORDER)]
            + [
                _cell(
                    ws,
                    f"=SUM({c}{first}:{c}{last})",
                    _F_BOLD,
                    _FILL_GROUP,
                    _FMT["int"],
                    border=_BORDER,
                    formula=True,
                )
                for c in "BCDEF"
            ]
        )
        ch = BarChart()
        ch.type, ch.grouping, ch.overlap = "bar", "stacked", 100
        ch.title = "Exceptions by group and severity"
        ch.height, ch.width = max(9.0, 0.5 * (last - first + 4)), 17
        ch.style, ch.varyColors = 2, False
        ch.add_data(
            Reference(ws, min_col=3, max_col=5, min_row=first - 1, max_row=last),
            titles_from_data=True,
        )
        ch.set_categories(Reference(ws, min_col=1, min_row=first, max_row=last))
        for ser, color in zip(ch.series, _SEV_COLORS, strict=False):
            _style_series(ser, color, "bar")
        _style_axes(ch, None, "#,##0")
        ch.x_axis.scaling.orientation = "maxMin"
        ch.x_axis.tickLblSkip = 1
        ch.legend.position, ch.legend.overlay = "b", False
        ch.title.overlay = False
        ws.add_chart(ch, f"H{first - 1}")
    for dim, label in (("product_code", "product"), ("branch_code", "branch")):
        s.append([])
        s.section(f"Exceptions by {label} (top 15)", 5)
        s.append(
            [
                _cell(ws, h, _F_HEAD, _FILL_HEAD, align=_WRAP, border=_BORDER)
                for h in (label.title(), "LANs flagged", "Exceptions", "High", "Amount at risk")
            ]
        )
        for v in con.execute(
            f"""SELECT coalesce(p.{dim}, '(not linked to a loan)'), count(DISTINCT x.lan_key),
                       count(*), count(*) FILTER (WHERE severity='High'),
                       sum(x.amount_at_risk)
                FROM _x x LEFT JOIN _profile p ON p.lan = x.lan_key
                GROUP BY 1 ORDER BY 3 DESC LIMIT 15"""
        ).fetchall():
            s.append(
                [_cell(ws, v[0], border=_BORDER)]
                + [_cell(ws, x, fmt=_FMT["int"], border=_BORDER) for x in v[1:4]]
                + [_cell(ws, v[4], fmt=_FMT["amount"], border=_BORDER)]
            )


# --- 3. Analytics lead sheet ---------------------------------------------------------------

_LEAD_COLS = [
    Col("S.No", "sno", "int"),
    Col("Ref", "ref"),
    Col("Analytic", "title", "text"),
    Col("What it tests (procedure)", "procedure", "text"),
    Col("Data source", "data_source", "text"),
    Col("Status", "status"),
    Col("Population", "population", "int"),
    Col("Exceptions", "exceptions", "int"),
    Col("High", "high", "int"),
    Col("Medium", "medium", "int"),
    Col("Low", "low", "int"),
    Col("Open", "open", "int"),
    Col("Amount at risk", "amount_at_risk", "amount"),
    Col("See exceptions", "link"),
    Col("Full list (CSV)", "csv"),
    Col("Parameters used", "parameters", "text"),
    Col("Auditor judgment", "judgment_note", "text"),
    Col("Run note", "message", "text"),
    Col("Auditor conclusion", "conclusion", "text"),
    Col("Prepared by / date", "prepared", "text"),
    Col("Reviewed by / date", "reviewed", "text"),
    Col("Open review notes", "open_notes", "int"),
]


def _signed(x: dict | None) -> str | None:
    if not x:
        return None
    out = f"{x.get('name')} · {str(x.get('at') or '')[:16].replace('T', ' ')}"
    return out + " (earlier run: sign again)" if x.get("stale") else out


def _lead(wb, title, ctx: Ctx, rows, con, rep_title, register, so=None) -> None:
    s = Sheet(
        wb,
        title,
        "AW-02",
        "Lead schedule of the analytics, in the order of the audit process.",
        _LEAD_COLS,
        ctx,
        freeze_col="D",
    )
    ws = s.ws
    first_report = dict(
        con.execute("SELECT check_ref, min(source_report) FROM _x GROUP BY 1").fetchall()
    )
    group = None
    for i, r in enumerate(rows, 1):
        if r["group"] != group:
            group = r["group"]
            s.group(group or "Other")
        rec = dict(r, sno=i)
        sign = (so or {}).get(r["ref"]) or {}
        rec["prepared"] = _signed(sign.get("preparer"))
        rec["reviewed"] = _signed(sign.get("reviewer"))
        rec["open_notes"] = sign.get("open_notes") or None
        p = rec.get("parameters")
        if p in ("{}", None):
            rec["parameters"] = None
        else:
            try:
                rec["parameters"] = (
                    ", ".join(f"{k} = {v}" for k, v in json.loads(p).items() if v is not None)
                    or None
                )
            except ValueError:
                pass
        cells = [_value_cell(ws, c, rec.get(c.key)) for c in _LEAD_COLS]
        rep = first_report.get(r["ref"])
        if r["exceptions"] and rep:
            cells[13] = _link(ws, _sheet_ref(rep_title.get(rep, register)), "Open sheet")
            cells[14] = _link(ws, f"{ctx.csv_rel}/{_file_slug(rep)}.csv", "Open CSV", external=True)
        cells[18] = _cell(ws, None, _F_INPUT, _FILL_INPUT, border=_BORDER)
        for j in (2, 3, 15, 16, 17):
            cells[j].alignment = Alignment(vertical="top")
        s.append(cells)
    s.filter()


# --- 4. Exception register -----------------------------------------------------------------


def _record_cols(con, where: str = "TRUE") -> list[Col]:
    """One column per standard record name present (other than the LAN, which is in the
    loan's terms): ``customer_id``, ``receipt_no`` ..."""
    types = [
        r[0]
        for r in con.execute(
            f"SELECT DISTINCT entity_type FROM _x WHERE {where} AND entity_type <> 'lan' ORDER BY 1"
        ).fetchall()
    ]
    seen, out = set(), []
    for t in types:
        c = insights.entity_column(t)
        if c not in seen and c != "lan":
            seen.add(c)
            c = c.replace(" | ", " + ")
            out.append(Col(c, f"rec:{c}"))
    return out


_PROFILE = [
    Col(
        h,
        k,
        {
            "customer_name": "text",
            "sanction_date": "date",
            "disbursement_date": "date",
            "sanction_amount": "amount",
            "disbursed_amount": "amount",
            "emi_amount": "amount",
            "tenure_months": "int",
            "balance_tenure_months": "int",
            "outstanding_principal": "amount",
            "dpd": "int",
        }.get(k, "code"),
    )
    for k, h in insights.PROFILE_COLUMNS
]


def _exc_query(where: str = "TRUE", extra: str = "") -> str:
    prof = ", ".join(f"p.{k} AS {k}" for k, _ in insights.PROFILE_COLUMNS if k != "lan")
    return f"""
        SELECT x.check_ref, c.title, c.ord, x.entity_type, x.entity_id, x.severity,
               x.amount_at_risk, x.expected, x.actual, x.difference, x.details,
               json_extract_string(x.details, '$.reason') AS reason, x.as_on_date,
               x.source_report, x.source_load_id, x.source_row_no, x.status AS disposition,
               x.reviewer, x.comment, x.lan_key AS lan, {prof} {extra}
        FROM _x x LEFT JOIN _checks c ON c.ref = x.check_ref
        LEFT JOIN _profile p ON p.lan = x.lan_key
        WHERE {where}
        ORDER BY coalesce(c.ord, 1e9), CASE x.severity WHEN 'High' THEN 0 WHEN 'Medium' THEN 1
                 ELSE 2 END, x.amount_at_risk DESC NULLS LAST, x.entity_id"""


def _prep(r: dict, files: dict, report_name: dict | None = None) -> dict:
    r["finding"] = insights.finding_text(
        r.get("reason"), r.get("expected"), r.get("actual"), r.get("details")
    )
    r["source_file"] = files.get(r.get("source_load_id"))
    key = insights.entity_column(r.get("entity_type")).replace(" | ", " + ")
    r["key_column"] = key
    r[f"rec:{key}"] = r.get("entity_id")
    try:
        d = json.loads(r.get("details") or "{}")
    except ValueError:
        d = {}
    shown = {"reason", "lan"} | {k for k, _ in insights.PROFILE_COLUMNS}
    r["other_details"] = (
        "; ".join(f"{k}: {v}" for k, v in d.items() if k not in shown and v not in (None, ""))[
            :1000
        ]
        or None
    )
    if report_name is not None:
        r["source_report"] = report_name.get(r.get("source_report"), r.get("source_report"))
    return r


_TAIL = [
    Col("Amount at risk", "amount_at_risk", "amount"),
    Col("Expected", "expected", "num"),
    Col("Actual", "actual", "num"),
    Col("Difference", "difference", "amount"),
    Col("As on", "as_on_date", "date"),
    Col("Source report", "source_report"),
    Col("Source file", "source_file", "text"),
    Col("Source row", "source_row_no", "int"),
    Col("Disposition", "disposition"),
    Col("Reviewer", "reviewer"),
    Col("Comment", "comment", "text"),
]


def _write_list(s: Sheet, csv_path: Path, rows: Iterable[dict], cap: int, total: int) -> None:
    out = _CsvOut(csv_path, s.cols)
    if total > cap:
        s.note(
            f"Showing the first {cap:,} of {total:,} rows. The full list is in "
            f"{s.ctx.csv_rel}/{csv_path.name}."
        )
    try:
        for r in rows:
            out.write(r)
            if out.rows <= cap:
                s.record(r)
    finally:
        out.close()
    s.filter()


def _register(wb, title, ctx: Ctx, con, files) -> None:
    rep_names = {r.slug: r.name for r in load_dictionary().reports}
    cols = [
        Col("S.No", "sno", "int"),
        Col("Analytic ref", "check_ref"),
        Col("Analytic", "title", "text"),
        Col("What was found", "finding", "text"),
        Col("Severity", "severity"),
        Col("Record key (standard column)", "key_column"),
        Col("Record key value", "entity_id"),
        *_PROFILE,
        Col("Other details", "other_details", "text"),
        *_TAIL,
    ]
    s = Sheet(
        wb,
        title,
        "AW-03",
        "Every exception in plain words, with the loan's terms and the review decision.",
        cols,
        ctx,
        freeze_col="E",
    )
    total = con.execute("SELECT count(*) FROM _x").fetchall()[0][0]

    def gen():
        for i, r in enumerate(_batches(con, _exc_query()), 1):
            r["sno"] = i
            yield _prep(r, files, rep_names)

    _write_list(s, ctx.csv_dir / "exception_register.csv", gen(), ctx.cap, total)


# --- per-report exception sheets -------------------------------------------------------------


def _report_sheet(wb, title, ctx: Ctx, con, slug: str, name: str, files) -> None:
    """The report's full exception list as CSV, and as a sheet when ``title`` is given."""
    where = f"x.source_report = {sql_str(slug)}"
    keys = [
        r[0]
        for r in con.execute(
            f"""SELECT k FROM (SELECT DISTINCT unnest(json_keys(details)) AS k FROM _x x
            WHERE {where} AND details IS NOT NULL) WHERE k NOT IN ('reason', 'lan')
            ORDER BY k"""
        ).fetchall()
    ]
    prof_keys = {k for k, _ in insights.PROFILE_COLUMNS}
    keys = [k for k in keys if k not in prof_keys][:60]
    extra = "".join(
        f", json_extract_string(x.details, {sql_str('$.' + k)}) AS {_q(k)}" for k in keys
    )
    cols = [
        Col("Analytic ref", "check_ref"),
        Col("Analytic", "title", "text"),
        Col("What was found", "finding", "text"),
        Col("Severity", "severity"),
        *_record_cols(con, f"source_report = {sql_str(slug)}"),
        *_PROFILE[:6],
        *[Col(k, f"d:{k}") for k in keys],
        *_TAIL,
    ]
    total = con.execute(f"SELECT count(*) FROM _x x WHERE {where}").fetchall()[0][0]

    def gen():
        for r in _batches(con, _exc_query(where, extra)):
            for k in keys:
                r[f"d:{k}"] = r.pop(k, None)
            yield _prep(r, files)

    path = ctx.csv_dir / f"{_file_slug(slug)}.csv"
    if title is None:
        out = _CsvOut(path, cols)
        try:
            for r in gen():
                out.write(r)
        finally:
            out.close()
        return
    s = Sheet(
        wb,
        title,
        f"AW-R-{slug[:10]}",
        f"Exceptions found in the {name} file(s). Filter 'Analytic ref' for one analytic.",
        cols,
        ctx,
        freeze_col="D",
    )
    _write_list(s, path, gen(), ctx.cap, total)


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


# --- 5. LAN-wise ---------------------------------------------------------------------------


def _lanwise(wb, title, ctx: Ctx, con) -> None:
    cols = [
        *_PROFILE,
        Col("Exceptions", "exceptions", "int"),
        Col("High", "high", "int"),
        Col("Medium", "medium", "int"),
        Col("Low", "low", "int"),
        Col("Analytics flagged", "analytics", "int"),
        Col("Analytic refs", "refs", "text"),
        Col("What was found", "findings", "text"),
        Col("Amount at risk", "amount_at_risk", "amount"),
        Col("Risk score", "risk_score", "num"),
        Col("Risk rating", "risk_rating"),
    ]
    s = Sheet(
        wb,
        title,
        "AW-04",
        "One row per LAN with every analytic that flagged it (sorted by risk score).",
        cols,
        ctx,
        freeze_col="B",
    )
    total = con.execute("SELECT count(*) FROM _lan_risk WHERE exceptions > 0").fetchall()[0][0]
    q = """
        WITH f AS (
          SELECT lan_key AS lan,
                 string_agg(x.check_ref || ' ' || coalesce(c.title, '') || ' (' || x.severity || ')'
                            || coalesce(': ' || json_extract_string(x.details, '$.reason'), ''),
                            '; ' ORDER BY c.ord) AS findings
          FROM _x x LEFT JOIN _checks c ON c.ref = x.check_ref
          WHERE lan_key IS NOT NULL GROUP BY lan_key)
        SELECT r.*, f.findings FROM _lan_risk r JOIN f USING (lan)
        WHERE r.exceptions > 0 ORDER BY r.risk_score DESC, r.lan"""
    _write_list(s, ctx.csv_dir / "lan_wise_exceptions.csv", _batches(con, q), ctx.cap, total)


# --- 6. Customer risk profile --------------------------------------------------------------


def _customers(wb, title, ctx: Ctx, con, st) -> None:
    n = st["outputs"]["risk_customers"]
    sc = st["scoring"]
    cols = [
        Col("Rank", "rank", "int"),
        Col("customer_id", "customer_id"),
        Col("Customer Name", "customer_name", "text"),
        Col("Risk score", "risk_score", "num"),
        Col("How the score is made", "basis", "text"),
        Col("Loans", "loans", "int"),
        Col("Loans flagged", "loans_flagged", "int"),
        Col("POS", "pos", "amount"),
        Col("Max DPD", "max_dpd", "int"),
        Col("Any NPA", "any_npa"),
        Col("Loan exceptions", "loan_exceptions", "int"),
        Col("Customer-level exceptions", "customer_exceptions", "int"),
        Col("High", "high", "int"),
        Col("Analytics flagged", "analytics", "int"),
        Col("Amount at risk", "amount_at_risk", "amount"),
        Col("Points: severity", "pts_severity", "num"),
        Col("Points: customer-level", "pts_customer_level", "num"),
        Col("Points: analytics", "pts_analytics", "num"),
        Col("Points: amount", "pts_amount", "num"),
        Col("Points: NPA", "pts_npa", "num"),
        Col("Points: DPD", "pts_dpd", "num"),
        Col("Analytic refs", "analytics_flagged", "text"),
        Col("Flagged LANs", "flagged_lans", "text"),
        Col("Auditor remarks", "remarks", "text"),
    ]
    s = Sheet(
        wb,
        title,
        "AW-05",
        f"The {n} customers with the highest risk scores, selected automatically.",
        cols,
        ctx,
        freeze_col="D",
    )
    sp = sc["severity_points"]
    s.note(
        f"Score = severity points (High {sp['High']}, Medium {sp['Medium']}, Low "
        f"{sp['Low']} per exception, on the customer's loans and on the customer) + "
        f"{sc['analytic_points']} per distinct analytic + {sc['amount_points_per_lakh']} "
        f"per lakh at risk (max {sc['amount_points_cap']}) + {sc['npa_points']} if any "
        f"loan is NPA + {sc['dpd_points_per_30']} per 30 days of the highest DPD. Change "
        "the points in Settings."
    )
    df = insights.customer_risk(con, n, sc)
    for i, r in enumerate(df.to_dict("records"), 1):
        parts = [
            f"{k} {r[c]:g}"
            for k, c in (
                ("severity", "pts_severity"),
                ("customer-level", "pts_customer_level"),
                ("analytics", "pts_analytics"),
                ("amount", "pts_amount"),
                ("NPA", "pts_npa"),
                ("DPD", "pts_dpd"),
            )
            if r[c]
        ]
        r.update(
            rank=i,
            basis=" + ".join(parts) + f" = {r['risk_score']:g}",
            any_npa="Yes" if r["any_npa"] else "No",
        )
        s.record(r, {"remarks": _FILL_INPUT})
    s.filter()


# --- 7. TOC/TOD sample ---------------------------------------------------------------------


def _sample(wb, title, ctx: Ctx, con, st, order) -> None:
    n = st["outputs"]["sample_size"]
    cols = [
        Col("Sample no", "sample_no", "int"),
        *_PROFILE,
        Col("Risk rating", "risk_rating"),
        Col("Risk score", "risk_score", "num"),
        Col("Basis for selection", "basis", "text"),
        Col("Analytic refs", "refs", "text"),
        Col("Exceptions", "exceptions", "int"),
        Col("TOC result", "toc", "text"),
        Col("TOD result", "tod", "text"),
        Col("Tested by / date", "tested_by", "text"),
        Col("Remarks", "remarks", "text"),
    ]
    s = Sheet(
        wb,
        title,
        "AW-06",
        f"A {n}-LAN sample for tests of control and detail, picked systematically.",
        cols,
        ctx,
        freeze_col="C",
    )
    s.note(
        "Picked in this order: (1) one LAN for every analytic with LAN-level exceptions, "
        "High-severity analytics first; (2) one LAN for every product not yet covered; "
        "(3) the highest risk scores; (4) clean loans across products by POS. A smaller "
        "sample keeps the earlier steps. Change the size in Settings."
    )
    df = insights.select_sample(con, n, order)
    if df.empty:
        s.note("No loans to sample: the Loan Master / EAD were not loaded.")
        return
    prof = con.sql("SELECT * FROM _profile").df().set_index("lan")
    inputs = {k: _FILL_INPUT for k in ("toc", "tod", "tested_by", "remarks")}
    for r in df.to_dict("records"):
        if r["lan"] in prof.index:
            p = prof.loc[r["lan"]]
            p = p.iloc[0] if hasattr(p, "iloc") and p.ndim > 1 else p
            for k, _ in insights.PROFILE_COLUMNS:
                if k != "lan" and k in p.index:
                    v = p[k]
                    r[k] = None if (v is None or (isinstance(v, float) and v != v)) else v
        s.record(r, inputs)
    s.filter()


# --- 8. Trend analysis ---------------------------------------------------------------------


def _trend(wb, title, ctx: Ctx, st, base: list[dict]) -> None:
    if not base:
        s = Sheet(wb, title, "AW-07", "Period-on-period trends.", [], ctx)
        s.note("No EAD tapes loaded, so there are no periods to compare.")
        return
    names = base[0]["periods"]
    n = len(names)
    widths = [45, 30] + [OTHER_WIDTH] * n
    s = Sheet(
        wb,
        title,
        "AW-07",
        "Period-on-period trends of the portfolio, flows and ratios, with the POS "
        "roll-forward and the income test (Excel formulas).",
        [],
        ctx,
        widths=widths,
        freeze_col="C",
    )
    ws = s.ws
    ws.freeze_panes = f"C{HEADER_ROWS + 2}"
    s.append(
        [
            _cell(ws, "Attribute", _F_HEAD, _FILL_HEAD, border=_BORDER),
            _cell(ws, "Source / formula", _F_HEAD, _FILL_HEAD, border=_BORDER),
        ]
        + [_cell(ws, p, _F_HEAD, _FILL_HEAD, align=_WRAP, border=_BORDER) for p in names]
    )
    s.append(
        [_cell(ws, "Closing tape", _F_BOLD, border=_BORDER), _cell(ws, "", border=_BORDER)]
        + [_cell(ws, t, fmt=_FMT["date"], border=_BORDER) for t in base[0]["closing_tapes"]]
    )
    row_of: dict[str, int] = {}
    src = {
        "days": "Days the period's flows cover",
        "loans": "EAD, closing tape",
        "pos": "EAD, closing tape",
        "overdue": "EAD, closing tape",
        "sma": "EAD, DPD 1-90",
        "gnpa": "EAD, NPA flag",
        "stage2": "EAD, stage",
        "stage3": "EAD, stage",
        "provision": "EAD, closing tape",
        "wroi": "EAD, POS-weighted",
        "disb": "Loan Master, disbursement date",
        "disb_n": "Loan Master, disbursement date",
        "coll": "Collection report, receipt date",
        "coll_p": "Collection report, receipt date",
        "income": "Interest file, tapes in period",
        "wo": "Write-off register",
        "closed": "Closed loan list",
    }
    s.section("A. Portfolio and flows", 2 + n)
    for r in base:
        row_of[r["key"]] = s.row + 1
        kind = {"count": "int", "amount": "amount", "rate": "pct"}[r["kind"]]
        s.append(
            [
                _cell(ws, r["label"], border=_BORDER),
                _cell(ws, src.get(r["key"], ""), _F_NOTE, border=_BORDER),
            ]
            + [_cell(ws, v, fmt=_FMT[kind], border=_BORDER) for v in r["values"]]
        )

    def col(i: int) -> str:
        return get_column_letter(3 + i)

    def formula_row(label: str, how: str, fn, kind: str = "pct", bold: bool = False) -> int:
        cells = [
            _cell(ws, label, _F_BOLD if bold else _F, border=_BORDER),
            _cell(ws, how, _F_NOTE, border=_BORDER),
        ]
        for i in range(n):
            f = fn(i)
            cells.append(
                _cell(
                    ws,
                    f,
                    _F_BOLD if bold else _F,
                    fmt=_FMT[kind],
                    border=_BORDER,
                    formula=bool(f and str(f).startswith("=")),
                )
            )
        s.append(cells)
        return s.row

    def ref(key: str, i: int) -> str | None:
        return f"{col(i)}{row_of[key]}" if key in row_of else None

    s.section("B. Ratios", 2 + n)
    ratio_rows = []
    for label, a, b, mult in (
        ("Gross NPA %", "gnpa", "pos", 100),
        ("Stage 2 % of POS", "stage2", "pos", 100),
        ("Stage 3 % of POS", "stage3", "pos", 100),
        ("SMA % of POS", "sma", "pos", 100),
        ("Provision coverage on GNPA %", "provision", "gnpa", 100),
        ("Average POS per live loan", "pos", "loans", 1),
        ("Collections as % of POS", "coll", "pos", 100),
    ):
        if a in row_of and b in row_of:
            ratio_rows.append(
                formula_row(
                    label,
                    f"= {a} / {b}" + (" × 100" if mult != 1 else ""),
                    lambda i, a=a, b=b, mult=mult: f'=IFERROR({ref(a, i)}/{ref(b, i)}*{mult},"")',
                    "pct" if mult != 1 else "amount",
                )
            )
    if "income" in row_of and "pos" in row_of:
        formula_row(
            "Yield on average POS % (annualised)",
            "income / average POS × 365 / days",
            lambda i: (
                (
                    f"=IFERROR({ref('income', i)}/AVERAGE({ref('pos', i - 1)},{ref('pos', i)})"
                    f'*365/{ref("days", i)}*100,"")'
                )
                if i
                else f'=IFERROR({ref("income", i)}/{ref("pos", i)}*365/{ref("days", i)}*100,"")'
            ),
        )

    if all(k in row_of for k in ("pos",)) and n > 1:
        s.section("C. POS roll-forward (inter-report reconciliation)", 2 + n)
        op = formula_row(
            "Opening POS",
            "previous period's closing POS",
            lambda i: f"={ref('pos', i - 1)}" if i else None,
            "amount",
        )
        add = [k for k in ("disb",) if k in row_of]
        sub = [k for k in ("coll_p", "wo") if k in row_of]
        exp = formula_row(
            "Expected closing POS",
            "opening + disbursed − principal collected − written off",
            lambda i: (
                (
                    "="
                    + f"{col(i)}{op}"
                    + "".join(f"+{ref(k, i)}" for k in add)
                    + "".join(f"-{ref(k, i)}" for k in sub)
                )
                if i
                else None
            ),
            "amount",
        )
        formula_row("Actual closing POS", "EAD", lambda i: f"={ref('pos', i)}", "amount")
        unx = formula_row(
            "Unexplained movement",
            "actual − expected",
            lambda i: f"={ref('pos', i)}-{col(i)}{exp}" if i else None,
            "amount",
            bold=True,
        )
        formula_row(
            "Unexplained as % of POS",
            "unexplained / actual × 100",
            lambda i: f'=IFERROR({col(i)}{unx}/{ref("pos", i)}*100,"")' if i else None,
        )
    if all(k in row_of for k in ("income", "pos", "wroi")):
        s.section("D. Interest income reasonableness", 2 + n)
        exp_i = formula_row(
            "Expected interest income",
            "average POS × weighted ROI × days / 365",
            lambda i: (
                (
                    f"=AVERAGE({ref('pos', i - 1)},{ref('pos', i)})*{ref('wroi', i)}/100*"
                    f"{ref('days', i)}/365"
                )
                if i
                else f"={ref('pos', i)}*{ref('wroi', i)}/100*{ref('days', i)}/365"
            ),
            "amount",
        )
        var = formula_row(
            "Variance (actual − expected)",
            "interest file − expected",
            lambda i: f"={ref('income', i)}-{col(i)}{exp_i}",
            "amount",
            bold=True,
        )
        formula_row(
            "Variance %",
            "variance / expected × 100",
            lambda i: f'=IFERROR({col(i)}{var}/{col(i)}{exp_i}*100,"")',
        )
    threshold = st["params"].get("swing_threshold_pct") or 20
    s.section(f"E. Period-on-period change (|change| above {threshold}% is shaded)", 2 + n)
    first_pct = None
    for r in base:
        if r["key"] in ("days", "wroi"):
            continue
        k = r["key"]
        kind = "int" if r["kind"] == "count" else "amount"
        formula_row(
            f"{r['label']}: change",
            "this period − previous",
            lambda i, k=k: f"={ref(k, i)}-{ref(k, i - 1)}" if i else None,
            kind,
        )
        rr = formula_row(
            f"{r['label']}: change %",
            "change / previous × 100",
            lambda i, k=k: (
                (f'=IFERROR(({ref(k, i)}-{ref(k, i - 1)})/ABS({ref(k, i - 1)})*100,"")')
                if i
                else None
            ),
        )
        first_pct = first_pct or rr
    last_row = s.row
    if first_pct and n > 1:
        rng = f"D{first_pct}:{col(n - 1)}{last_row}"
        ws.conditional_formatting.add(
            rng,
            FormulaRule(
                formula=[
                    f'AND(ISNUMBER(D{first_pct}),ISNUMBER(SEARCH("change %",'
                    f"$A{first_pct})),ABS(D{first_pct})>{float(threshold)})"
                ],
                fill=_FILL_SEV["High"],
            ),
        )
    if n > 1 and "pos" in row_of:
        ch = LineChart()
        ch.title, ch.height, ch.width = "POS and Gross NPA by period", 8, 18
        ch.add_data(
            Reference(ws, min_col=2, max_col=2 + n, min_row=row_of["pos"]),
            from_rows=True,
            titles_from_data=True,
        )
        if "gnpa" in row_of:
            ch.add_data(
                Reference(ws, min_col=2, max_col=2 + n, min_row=row_of["gnpa"]),
                from_rows=True,
                titles_from_data=True,
            )
        ch.set_categories(Reference(ws, min_col=3, max_col=2 + n, min_row=HEADER_ROWS + 1))
        for ser, color in zip(ch.series, ["1F3864", "E04F5F"], strict=False):
            _style_series(ser, color, "line")
        _style_axes(ch, None, "#,##0")
        ch.legend.position, ch.legend.overlay = "b", False
        ws.add_chart(ch, f"{get_column_letter(n + 4)}10")
        if "disb" in row_of and "coll" in row_of:
            b = BarChart()
            b.title, b.height, b.width = "Disbursements and collections", 8, 18
            for k in ("disb", "coll"):
                b.add_data(
                    Reference(ws, min_col=2, max_col=2 + n, min_row=row_of[k]),
                    from_rows=True,
                    titles_from_data=True,
                )
            b.set_categories(Reference(ws, min_col=3, max_col=2 + n, min_row=HEADER_ROWS + 1))
            for ser, color in zip(b.series, ["1F3864", "8DBA1F"], strict=False):
                _style_series(ser, color, "bar")
            _style_axes(b, None, "#,##0")
            b.legend.position, b.legend.overlay = "b", False
            ws.add_chart(b, f"{get_column_letter(n + 4)}28")


# --- 9. Control totals and data profile ----------------------------------------------------


def _totals(wb, title, ctx: Ctx, e: Engagement) -> None:
    cols = [
        Col("Report", "Report"),
        Col("File", "File", "text"),
        Col("Tape date", "Tape date", "date"),
        Col("Rows received", "Rows received", "int"),
        Col("Rows loaded", "Rows loaded", "int"),
        Col("Rows rejected", "Rows rejected", "int"),
        Col("Duplicate keys", "Duplicate keys", "int"),
        Col("Amount column (standard)", "Amount column"),
        Col("Total", "Total", "amount"),
        Col("Agrees to (client report / GL)", "agrees", "text"),
        Col("Difference", "diff", "amount"),
    ]
    s = Sheet(
        wb,
        title,
        "AW-08",
        "Rows and amount totals of every file read, to cross-check with other data.",
        cols,
        ctx,
    )
    df = insights.control_totals(e)
    s.note(
        "Totals are of the rows loaded. Filter a report and use the SUBTOTAL row below "
        "for the filtered total; record the figure it agrees to in the yellow column."
    )
    first = s.row + 2
    s.append(
        [_cell(s.ws, "Filtered total", _F_BOLD, _FILL_GROUP, border=_BORDER)]
        + [_cell(s.ws, None, fill=_FILL_GROUP) for _ in range(7)]
        + [
            _cell(
                s.ws,
                f"=SUBTOTAL(9,I{first}:I{first + max(len(df), 1)})",
                _F_BOLD,
                _FILL_GROUP,
                _FMT["amount"],
                border=_BORDER,
                formula=True,
            )
        ]
    )
    for r in df.to_dict("records"):
        r["agrees"] = None
        r["diff"] = None
        s.record(r, {"agrees": _FILL_INPUT, "diff": _FILL_INPUT})
    s.filter()


def _profile(wb, title, ctx: Ctx, e: Engagement, con) -> None:
    cols = [
        Col("Report", "Report"),
        Col("File", "File", "text"),
        Col("Tape date", "Tape date", "date"),
        Col("Column (standard)", "Column (standard)"),
        Col("Type", "Type"),
        Col("In file", "In file"),
        Col("Rows", "Rows", "int"),
        Col("Filled", "Filled", "int"),
        Col("Missing", "Missing", "int"),
        Col("Missing %", "Missing %", "pct"),
        Col("Distinct (approx.)", "Distinct (approx.)", "int"),
        Col("Min", "Min"),
        Col("Max", "Max"),
        Col("Total", "Total", "amount"),
        Col("Negatives", "Negatives", "int"),
        Col("Zeros", "Zeros", "int"),
    ]
    s = Sheet(
        wb,
        title,
        "AW-09",
        "Column-by-column profile of every file: completeness, ranges and totals.",
        cols,
        ctx,
        freeze_col="E",
    )
    df = insights.data_profile(e, con)
    s.note(
        "Missing = blank or a null word (NA, NULL, -). A column 'In file: No' was not in "
        "the client's file. Shaded rows have more than 20% missing."
    )
    for r in df.to_dict("records"):
        fills = {}
        if r.get("Missing %") and r["Missing %"] > 20:
            fills = {"Missing %": _FILL_SEV["Medium"], "Missing": _FILL_SEV["Medium"]}
        s.record(r, fills)
    s.filter()


# --- Materiality, draft observations, review and sign-off -----------------------------------


def _materiality(wb, title, ctx: Ctx, mat: dict) -> None:
    s = Sheet(
        wb,
        title,
        "AW-01A",
        "Materiality for the limited review (SA 320 / SRE 2410), as set on the settings screen.",
        [],
        ctx,
        widths=[40, 24, 70],
    )
    ws = s.ws
    s.section("Materiality", 3)
    rows = (
        ("Benchmark", mat.get("benchmark_label"), mat.get("benchmark_source")),
        ("Benchmark amount", mat.get("benchmark_amount"), None),
        ("Overall materiality %", mat.get("overall_pct"), "of the benchmark"),
        ("Overall materiality", mat.get("overall"), None),
        ("Performance materiality %", mat.get("performance_pct"), "of overall materiality"),
        ("Performance materiality", mat.get("performance"), None),
        ("Clearly trivial %", mat.get("trivial_pct"), "of overall materiality"),
        ("Clearly trivial threshold", mat.get("trivial"), None),
        ("Rationale", mat.get("rationale") or None, None),
    )
    for label, v, note in rows:
        is_amt = isinstance(v, float) and "%" not in label
        s.append(
            [
                _cell(ws, label, _F_BOLD, _FILL_LABEL, border=_BORDER),
                _cell(ws, v, fmt=_FMT["amount"] if is_amt else None, border=_BORDER),
                _cell(ws, note, _F_NOTE),
            ]
        )
    s.append([])
    s.note(
        "Fraud, control and regulatory findings are treated as material by nature, whatever "
        "the amount (SA 320 para A2, SA 240). Change the benchmark and percentages on the "
        "settings screen; the draft observations are ranked against these amounts."
    )


_OBS_COLS = [
    Col("No", "no", "int"),
    Col("Priority", "priority"),
    Col("Ref", "ref"),
    Col("Area", "area", "text"),
    Col("Observation", "title", "text"),
    Col("Criteria", "criteria", "text"),
    Col("Condition", "condition", "text"),
    Col("Examples", "examples", "text"),
    Col("Effect / risk", "effect", "text"),
    Col("Recommendation", "recommendation", "text"),
    Col("Exposure", "amount_at_risk", "amount"),
    Col("Above PM", "above_pm"),
    Col("Cause (auditor)", "cause", "text"),
    Col("Management response", "management_response", "text"),
    Col("Include in report? (Y/N)", "include"),
]


def _observations(wb, title, ctx: Ctx, obs: list[dict], register: str) -> None:
    s = Sheet(
        wb,
        title,
        "AW-01B",
        "Draft limited-review observations from the exceptions still open or confirmed after "
        "review, ranked by priority. Drafts: edit before use.",
        _OBS_COLS,
        ctx,
        freeze_col="E",
    )
    ws = s.ws
    for o in obs:
        rec = dict(o, examples="\n".join(o.get("examples") or []))
        rec["above_pm"] = "Yes" if o.get("above_performance_materiality") else "No"
        fill = {"priority": _FILL_GROUP} if o["priority"] == "High" else None
        cells = [_value_cell(ws, c, rec.get(c.key), (fill or {}).get(c.key)) for c in _OBS_COLS]
        for j in (12, 13, 14):
            cells[j] = _cell(ws, None, _F_INPUT, _FILL_INPUT, border=_BORDER)
        for c in cells:
            c.alignment = Alignment(vertical="top", wrap_text=True)
        s.append(cells)
    if not obs:
        s.note("No observations: every exception is explained, trivial or a listing.")
    s.filter()


_SIGN_COLS = [
    Col("Ref", "ref"),
    Col("Analytic", "title", "text"),
    Col("Status", "status"),
    Col("Prepared by / date", "prepared", "text"),
    Col("Reviewed by / date", "reviewed", "text"),
    Col("Open review notes", "open_notes", "int"),
]


def _signoff_sheet(wb, title, ctx: Ctx, e, rows, so) -> None:
    from lekha import signoff

    s = Sheet(
        wb,
        title,
        "AW-12",
        "Preparer and reviewer sign-off of each analytic, review notes and the audit trail.",
        _SIGN_COLS,
        ctx,
    )
    ws = s.ws
    for r in rows:
        if r["status"] == "Not started":
            continue
        x = so.get(r["ref"]) or {}
        s.record(
            {
                "ref": r["ref"],
                "title": r["title"],
                "status": r["status"],
                "prepared": _signed(x.get("preparer")),
                "reviewed": _signed(x.get("reviewer")),
                "open_notes": x.get("open_notes") or None,
            }
        )
    s.append([])
    s.section("Review notes", 6)
    heads = ("Ref", "Note", "Raised by / date", "Response", "Cleared by / date", "Status")
    s.append([_cell(ws, h, _F_HEAD, _FILL_HEAD, border=_BORDER) for h in heads])
    notes = signoff.notes(e)
    for n in notes:
        s.append(
            [
                _cell(ws, n["ref"] or "General", border=_BORDER),
                _cell(ws, n["text"], align=_WRAP, border=_BORDER),
                _cell(
                    ws,
                    f"{n['raised_by']} · {n['raised_at'][:16].replace('T', ' ')}",
                    border=_BORDER,
                ),
                _cell(ws, n["response"], align=_WRAP, border=_BORDER),
                _cell(
                    ws,
                    f"{n['cleared_by']} · {n['cleared_at'][:16].replace('T', ' ')}"
                    if n["cleared_at"]
                    else None,
                    border=_BORDER,
                ),
                _cell(ws, n["status"].title(), border=_BORDER),
            ]
        )
    if not notes:
        s.note("No review notes raised.")
    s.append([])
    s.section("Audit trail (latest 2,000 events)", 6)
    heads = ("When (UTC)", "Event", "By", "Details", "Windows user", "Id")
    s.append([_cell(ws, h, _F_HEAD, _FILL_HEAD, border=_BORDER) for h in heads])
    skip = {"id", "at", "event", "name", "os_user"}
    for ev in list(reversed(signoff.events(e)))[:2000]:
        det = "; ".join(f"{k}: {v}" for k, v in ev.items() if k not in skip and v not in (None, ""))
        s.append(
            [
                _cell(ws, str(ev.get("at", "")).replace("T", " "), border=_BORDER),
                _cell(ws, str(ev.get("event", "")).replace("_", " "), border=_BORDER),
                _cell(ws, ev.get("name"), border=_BORDER),
                _cell(ws, det[:500], align=_WRAP, border=_BORDER),
                _cell(ws, ev.get("os_user"), border=_BORDER),
                _cell(ws, ev.get("id"), border=_BORDER),
            ]
        )


# --- RBI and Ind AS schedules --------------------------------------------------------------


def _schedules(wb, title, ctx: Ctx, con, st: dict) -> None:
    from lekha.reporting import schedules as sc

    s = Sheet(
        wb,
        title,
        "AW-09A",
        "Recompute the RBI and Ind AS loan notes from the tapes, to agree to the client's "
        "financial results and RBI returns.",
        [],
        ctx,
        widths=[44, 18, 18, 18, 18, 18, 18, 18],
    )
    ws = s.ws
    try:
        opening, closing = sc.tapes_for(con, st["review"].get("period_start"), ctx.as_on)
    except Exception:  # noqa: BLE001 - no EAD loaded
        opening = closing = None
    if closing is None:
        s.note("No EAD tape loaded: the schedules need at least one EAD tape.")
        return
    rates = st.get("iracp") or {}
    amt, pct = _FMT["amount"], "0.00"

    def head(*hs):
        s.append([_cell(ws, h, _F_HEAD, _FILL_HEAD, align=_WRAP, border=_BORDER) for h in hs])

    def line(label, *vals, bold=False, fmt=amt):
        s.append(
            [_cell(ws, label, _F_BOLD if bold else _F, border=_BORDER)]
            + [
                _cell(ws, v, _F_BOLD if bold else _F, fmt=fmt if isinstance(v, float) else None,
                      border=_BORDER)
                for v in vals
            ]
        )  # fmt: skip

    # 1. IRACP vs Ind AS 109
    r = sc.iracp_vs_ecl(con, closing, rates)
    s.section(f"1. IRACP provisions vs Ind AS 109 impairment allowance at {closing}", 8)
    head(
        "Asset classification as per RBI norms",
        "Asset classification as per Ind AS 109",
        "Loans",
        "Gross carrying amount as per Ind AS",
        "Loss allowance (provision) required under Ind AS 109",
        "Net carrying amount",
        "Provision required as per IRACP norms",
        "Difference between IRACP and Ind AS 109 provision",
    )
    for x in r["rows"]:
        line(x["rbi_class"], x["stage"], x["loans"], x["gross"], x["ecl"], x["net"],
             x["iracp"], x["difference"])  # fmt: skip
    t = r["total"]
    line("Total", "", t["loans"], t["gross"], t["ecl"], t["net"], t["iracp"], t["difference"],
         bold=True)  # fmt: skip
    s.append([])
    line("Impairment reserve required (IRACP above Ind AS 109, in aggregate)",
         r["impairment_reserve"], bold=True)  # fmt: skip
    line("Gross NPA (recomputed)", r["gnpa"])
    line("Gross NPA %", r["gnpa_pct"], fmt=pct)
    line("Net NPA", r["nnpa"])
    line("Net NPA %", r["nnpa_pct"], fmt=pct)
    line("Provision coverage on NPAs %", r["pcr_pct"], fmt=pct)
    line("Loans whose recomputed NPA status differs from the client's flag",
         r["flag_mismatch"]["loans"], r["flag_mismatch"]["pos"])  # fmt: skip
    line("NPAs (RBI) not in Stage 3 (Ind AS)", r["npa_not_stage3"]["loans"],
         r["npa_not_stage3"]["pos"])  # fmt: skip
    rt = r["rates"]
    s.note(
        "RBI class recomputed from DPD at borrower level (every loan of a borrower with a loan "
        "at 90+ DPD is an NPA); Doubtful after 12 months as NPA. IRACP rates used: standard "
        f"{rt['standard_pct']}%, sub-standard {rt['substandard_pct']}%, doubtful secured "
        f"{rt['d1_secured_pct']}/{rt['d2_secured_pct']}/{rt['d3_secured_pct']}%, doubtful "
        f"unsecured {rt['doubtful_unsecured_pct']}%, loss {rt['loss_pct']}% (settings: iracp). "
        "Secured portion = covered amount on the tape. Under RBI's Ind AS circular of 13 March "
        "2020 the shortfall is appropriated from net profit to an Impairment Reserve."
    )
    s.append([])

    # 2. NPA movement
    if opening != closing:
        m = sc.npa_movement(con, opening, closing, rates)
        s.section(f"2. Movement of Gross NPAs, {opening} to {closing}", 8)
        head("Particulars", "Amount", "Loans")
        for label, k, n in (
            ("Opening gross NPA", "opening", None),
            ("Add: additions during the period", "additions", "additions_n"),
            ("Less: upgradations", "upgrades", "upgrades_n"),
            ("Less: recoveries on continuing NPAs", "recoveries", None),
            ("Less: write-offs", "write_offs", "write_offs_n"),
            ("Less: assigned or sold", "sold", None),
            ("Less: closed or settled", "closed", None),
            ("Closing gross NPA", "closing", None),
        ):
            line(label, m[k], m[n] if n else None, bold=k in ("opening", "closing"))
        line("Difference (should be nil)", m["check"])
        s.append([])
        head("Ratios", "Opening", "Closing")
        line("Gross NPA %", m["opening_gnpa_pct"], m["closing_gnpa_pct"], fmt=pct)
        line("Net NPA %", m["opening_nnpa_pct"], m["closing_nnpa_pct"], fmt=pct)
        line("Provision coverage %", m["opening_pcr_pct"], m["closing_pcr_pct"], fmt=pct)
        line("Provisions held on NPAs (ECL)", m["opening_provision"], m["closing_provision"])
        s.append([])

        # 3. Ind AS 107 stage movement
        sm = sc.stage_movement(con, opening, closing, rates)
        for kind, label in (("gross", "gross carrying amount"), ("ecl", "loss allowance (ECL)")):
            s.section(f"3{'a' if kind == 'gross' else 'b'}. Ind AS 107: movement in {label} "
                      f"by stage, {opening} to {closing}", 8)  # fmt: skip
            head("Particulars", "Stage 1", "Stage 2", "Stage 3", "Total")
            for ln in sm["lines"]:
                v = sm[kind][ln]
                line(ln, *v, sum(v), bold=ln in ("Opening balance", "Closing balance"))
            s.append([])
        s.section("3c. Stage transition matrix (opening principal of loans on both tapes)", 8)
        head("Opening stage \\ closing stage", "Stage 1", "Stage 2", "Stage 3", "Total")
        for i, row in enumerate(sm["transition"], 1):
            line(f"Stage {i}", *row, sum(row))
        s.append([])
    else:
        s.note("Only one EAD tape in the period: the movement schedules need two.")

    # 4. Disclosures
    d = sc.disclosures(con, closing)
    s.section(f"4. Schedule III and RBI disclosures at {closing}", 8)
    head("Loans (Schedule III, Division III)", "Loans", "Gross", "ECL", "% of gross")
    for x in d["security"]:
        line(x["kind"], x["loans"], x["gross"], x["ecl"], x["share_pct"])
    s.append([])
    head("Concentration of advances", "Amount", "% of total")
    line("Total advances to the twenty largest borrowers", d["top20_total"], d["top20_pct"])
    line("Total exposure to the top four NPA accounts", d["top4_total"],
         d["top4_pct_of_gnpa"])  # fmt: skip
    s.note("The top-four NPA percentage is of gross NPAs.")
    s.append([])
    head("Twenty largest borrowers", "Loans", "Exposure", "% of total")
    for x in d["top20"]:
        line(str(x["borrower"]), x["loans"], x["exposure"],
             x["exposure"] * 100 / d["gross"] if d["gross"] else None)  # fmt: skip
    s.append([])
    head("Exposure by product", "Loans", "Gross", "% of total", "Gross NPA", "GNPA %", "ECL")
    for x in d["product"]:
        line(x["product"], x["loans"], x["gross"], x["share_pct"], x["gnpa"], x["gnpa_pct"],
             x["ecl"])  # fmt: skip
    s.append([])
    rs = d["restructured"]
    head("Restructured loans", "Loans", "Gross", "of which NPA (loans)", "NPA gross", "ECL")
    line("Restructured (flag on the tape)", rs["loans"], rs["gross"], rs["npa_loans"],
         rs["npa_gross"], rs["ecl"])  # fmt: skip


# --- Charts: management MIS and audit risk -------------------------------------------------

_PALETTE = ["1F3864", "7C5CFF", "8DBA1F", "F28C38", "2BB3C0", "E04F5F", "8C96A8", "C9A227"]
_ACCENTS = ["F28C38", "E04F5F", "2BB3C0"]
_SEV_COLORS = ["E04F5F", "F28C38", "B4BCC8"]  # High, Medium, Low


def _style_series(ser, color: str, kind: str) -> None:
    from openpyxl.chart.marker import Marker

    gp = ser.graphicalProperties
    if kind == "line":
        gp.line.solidFill = color
        gp.line.width = 28575  # 2.25 pt
        ser.smooth = False
        ser.marker = Marker(symbol="circle", size=6)
        ser.marker.graphicalProperties = GraphicalProperties(solidFill=color)
        ser.marker.graphicalProperties.line.solidFill = "FFFFFF"
    else:
        gp.solidFill = color
        gp.line.solidFill = color


def _style_axes(ch, title: str | None, fmt: str | None) -> None:
    grid = GraphicalProperties()
    grid.line.solidFill = "E3E6EC"
    ch.y_axis.majorGridlines = ChartLines(spPr=grid)
    for ax in (ch.x_axis, ch.y_axis):
        ax.delete = False
        ax.graphicalProperties = GraphicalProperties()
        ax.graphicalProperties.line.solidFill = "BFC5D0"
    del title  # units are in the chart title; axis titles overlap the tick labels
    if fmt:
        ch.y_axis.number_format = fmt
        ch.y_axis.numFmt.sourceLinked = False if ch.y_axis.numFmt is not None else None
    ch.y_axis.scaling.min = 0 if fmt == "0%" else ch.y_axis.scaling.min


_CHART_ROWS = 20  # rows reserved per chart block (a 9.5 cm chart is about 19 rows)


def _charts(wb, title, ctx: Ctx, con, run) -> None:
    from openpyxl.chart import DoughnutChart
    from openpyxl.chart.label import DataLabelList
    from openpyxl.chart.series import DataPoint

    from lekha.reporting import portfolio as pf
    from lekha.reporting.dashboard import dashboard

    s = Sheet(
        wb,
        title,
        "AW-01C",
        "Management MIS and audit-risk charts from the tapes and the run. Every chart reads "
        "the table to its left, so it can be copied into a report or re-pointed.",
        [],
        ctx,
        widths=[26, 16, 16, 16, 16, 16, 3] + [10] * 14,
    )
    ws = s.ws
    try:
        d = dashboard(con, run)
        aum = pf.aum_trend(con)
        dpd = pf.dpd_mix(con)
    except Exception:  # noqa: BLE001 - no EAD loaded
        s.note("No EAD tape loaded: the charts need the EAD (POS) report.")
        return
    if aum.empty:
        s.note("No EAD tape loaded: the charts need the EAD (POS) report.")
        return

    def num(v):
        try:
            return None if v is None else float(v)
        except (TypeError, ValueError):
            return None

    def block(heading, note, headers, rows, kind="col", stacked=False, pct=False,
              fmts=None, line_cols=(), axis=None, only=None, colors=None,
              axis_fmt=None):  # fmt: skip
        """Write a section, a small table and a styled chart of it to the right.

        ``only`` limits the charted columns (1-based sheet columns); ``line_cols`` go on a
        secondary axis as lines; ``colors`` overrides the palette per series."""
        if not rows:
            return
        s.section(heading, 6)
        if note:
            s.note(note)
        top = s.row + 1
        s.append([_cell(ws, h, _F_HEAD, _FILL_HEAD, align=_WRAP, border=_BORDER) for h in headers])
        first = s.row + 1
        for r in rows:
            cells = [_cell(ws, r[0], border=_BORDER)]
            for j, v in enumerate(r[1:], 1):
                f = (fmts or {}).get(j) or ("0.00" if pct else _FMT["amount"])
                cells.append(_cell(ws, v, fmt=f, border=_BORDER))
            s.append(cells)
        last = s.row
        n = len(headers)
        pal = list(colors or _PALETTE)
        cats = Reference(ws, min_col=1, min_row=first, max_row=last)
        if kind == "doughnut":
            ch = DoughnutChart()
            ch.add_data(Reference(ws, min_col=2, min_row=first - 1, max_row=last),
                        titles_from_data=True)  # fmt: skip
            ch.set_categories(cats)
            ser = ch.series[0]
            for k in range(len(rows)):
                pt = DataPoint(idx=k)
                pt.graphicalProperties.solidFill = pal[k % len(pal)]
                pt.graphicalProperties.line.solidFill = "FFFFFF"
                ser.dPt.append(pt)
            ch.dataLabels = DataLabelList()
            ch.dataLabels.showPercent = True
            for flag in ("showVal", "showCatName", "showSerName", "showLeaderLines",
                         "showLegendKey"):  # fmt: skip
                setattr(ch.dataLabels, flag, False)
            ch.holeSize = 60
            ch.legend.position = "r"
        else:
            ch = LineChart() if kind == "line" else BarChart()
            if kind in ("col", "bar"):
                ch.type = "bar" if kind == "bar" else "col"
                ch.gapWidth = 50
                if stacked:
                    ch.grouping, ch.overlap = ("percentStacked" if pct else "stacked"), 100
            cols = [c for c in (only or range(2, n + 1)) if c not in line_cols]
            for c in cols:
                ch.add_data(Reference(ws, min_col=c, min_row=first - 1, max_row=last),
                            titles_from_data=True)  # fmt: skip
            ch.set_categories(cats)
            for k, ser in enumerate(ch.series):
                _style_series(ser, pal[k % len(pal)], kind)
            ch.varyColors = False
            _style_axes(ch, axis, axis_fmt or ("0%" if stacked and pct else None))
            if line_cols:
                ln = LineChart()
                for c in line_cols:
                    ln.add_data(Reference(ws, min_col=c, min_row=first - 1, max_row=last),
                                titles_from_data=True)  # fmt: skip
                for k, ser in enumerate(ln.series):
                    _style_series(ser, _ACCENTS[k % len(_ACCENTS)], "line")
                ln.varyColors = False
                ln.y_axis.axId = 200
                ln.y_axis.crosses = "max"
                ln.y_axis.majorGridlines = None
                ln.y_axis.delete = False
                ch += ln
            if kind == "bar":
                ch.x_axis.scaling.orientation = "maxMin"  # first row at the top
                ch.x_axis.tickLblSkip = 1
            if len(ch.series) + len(line_cols) <= 1:
                ch.legend = None
            else:
                ch.legend.position = "b"
                ch.legend.overlay = False
        ch.title = heading.split(". ", 1)[-1]
        ch.title.overlay = False
        ch.style = 2
        ch.height, ch.width = 9.5, 17
        ws.add_chart(ch, f"H{top}")
        while s.row < top + _CHART_ROWS - 2:
            s.append([])
        s.append([])

    cr = 1e7  # amounts in crore keep the axes readable
    tapes = sorted({t for t in aum.tape})
    prods = list(aum.groupby("product").pos.sum().sort_values(ascending=False).index)
    lab = [t.strftime("%b %y") for t in tapes]
    pv = {(t, p): v for t, p, v in zip(aum.tape, aum["product"], aum.pos, strict=True)}

    s.section("MANAGEMENT MIS", 6)
    s.append([])
    block(
        "1. Principal outstanding by product (₹ crore)",
        "Each EAD tape; stacked by product.",
        ["Tape", *prods],
        [[lab[i], *[round((pv.get((t, p)) or 0) / cr, 2) for p in prods]]
         for i, t in enumerate(tapes)],
        stacked=True, fmts={j: "#,##0.00" for j in range(1, len(prods) + 1)}, axis="₹ crore",
    )  # fmt: skip
    last = aum[aum.tape == tapes[-1]].sort_values("pos", ascending=False)
    block(
        "2. Product mix (share of principal outstanding)",
        f"Latest tape {lab[-1]}.",
        ["Product", "POS (₹ crore)"],
        [[r["product"], round(r["pos"] / cr, 2)] for r in last.to_dict(orient="records")],
        kind="doughnut", fmts={1: "#,##0.00"},
    )  # fmt: skip
    flows = [f for f in d.get("flows") or []][-18:]
    block(
        "3. Disbursements and collections (₹ crore) with collection efficiency",
        "Last 18 months. Efficiency = collections as % of EMI demand in the month (line, "
        "right axis).",
        ["Month", "Disbursed", "Collected", "Collection efficiency %"],
        [[f["month"], round((num(f.get("disb")) or 0) / cr, 2),
          round((num(f.get("coll")) or 0) / cr, 2),
          None if f.get("efficiency_pct") is None else round(f["efficiency_pct"], 1)]
         for f in flows],
        fmts={1: "#,##0.00", 2: "#,##0.00", 3: "0.0"}, line_cols=(4,), axis="₹ crore",
    )  # fmt: skip
    block(
        "4. New loans disbursed per month",
        None,
        ["Month", "Loans"],
        [[f["month"], f.get("disb_n") or 0] for f in flows],
        fmts={1: "#,##0"}, colors=["7C5CFF"],
    )  # fmt: skip
    yl = d.get("yield") or []
    block(
        "5. Yield and weighted ROI (%)",
        "Yield = interest income on average POS, annualised; ROI weighted by POS.",
        ["Tape", "Weighted ROI %", "Yield %"],
        [[str(y["tape"]), num(y.get("wroi")), num(y.get("yield_pct"))] for y in yl],
        kind="line", pct=True,
    )  # fmt: skip
    for key, label in (("ticket", "Ticket size"), ("roi", "ROI"), ("tenure", "Tenure")):
        rows = (d.get("distributions") or {}).get(key) or []
        block(
            f"{5 + ('ticket', 'roi', 'tenure').index(key) + 1}. {label} distribution "
            "(loans disbursed)",
            None,
            ["Bucket", "Loans", "Amount (₹ crore)"],
            [[b["bucket"], b["loans"], round((num(b.get("amount")) or 0) / cr, 2)] for b in rows],
            fmts={1: "#,##0", 2: "#,##0.00"}, line_cols=(3,),
        )  # fmt: skip
    block(
        "9. Branch concentration (top branches by POS)",
        "Share of POS and NPA % by branch.",
        ["Branch", "POS (₹ crore)", "Share %", "NPA %"],
        [[b["k"], round((num(b["pos"]) or 0) / cr, 2), num(b.get("share_pct")),
          num(b.get("npa_pct"))] for b in (d.get("branches") or [])],
        kind="bar", fmts={1: "#,##0.00", 2: "0.00", 3: "0.00"}, only=(2,),
    )  # fmt: skip

    s.section("AUDIT RISK", 6)
    s.append([])
    lt = dpd[dpd.tape == dpd.tape.max()].sort_values("order")
    block(
        "10. Principal outstanding by days past due (₹ crore)",
        f"Latest tape {lab[-1]}.",
        ["DPD bucket", "POS (₹ crore)", "Loans"],
        [[r["bucket"], round(r["pos"] / cr, 2), r["loans"]] for r in lt.to_dict(orient="records")],
        fmts={1: "#,##0.00", 2: "#,##0"}, line_cols=(3,),
    )  # fmt: skip
    sm = d.get("stage_mix") or []
    stages = sorted({x["stage"] for x in sm})
    smv = {(str(x["tape"]), x["stage"]): num(x["pos"]) or 0 for x in sm}
    st_tapes = sorted({str(x["tape"]) for x in sm})
    tot = {t: sum(smv.get((t, g), 0) for g in stages) or 1 for t in st_tapes}
    risky = [g for g in stages if not g.upper().endswith("1")]
    block(
        "11. Stage 2 and Stage 3 by tape (% of POS)",
        "Stage 1 is the rest of the book.",
        ["Tape", *[f"{g.title().replace('Stage', 'Stage ')} %" for g in risky]],
        [[t, *[smv.get((t, g), 0) * 100 / tot[t] for g in risky]] for t in st_tapes],
        pct=True, colors=["F28C38", "E04F5F", "8C96A8"],
    )  # fmt: skip
    npa = dpd.assign(npa=dpd["order"] >= 4).groupby("tape")
    gn = [
        [t.strftime("%b %y"), float(g[g["order"] >= 4].pos.sum() * 100 / (g.pos.sum() or 1))]
        for t, g in npa
    ]
    block("12. Gross NPA % by tape (90+ DPD)", None, ["Tape", "Gross NPA %"], gn, kind="line",
          pct=True, colors=["E04F5F"])  # fmt: skip
    block(
        "13. Vintage delinquency (% of the quarter's POS today)",
        "By disbursement quarter: share now 30+ and 90+ DPD.",
        ["Vintage", "30+ DPD %", "90+ DPD %"],
        [[v["vintage"], num(v.get("dpd30_pct")), num(v.get("dpd90_pct"))]
         for v in d.get("vintage") or []],
        pct=True, colors=["F28C38", "E04F5F"],
    )  # fmt: skip
    block(
        "14. Dealer / channel concentration",
        "Top sources by POS, with the share 30+ DPD.",
        ["Dealer", "POS (₹ crore)", "Share %", "30+ DPD %"],
        [[x["k"], round((num(x["pos"]) or 0) / cr, 2), num(x.get("share_pct")),
          num(x.get("dpd30_pct"))] for x in (d.get("dealers") or [])],
        kind="bar", fmts={1: "#,##0.00", 2: "0.00", 3: "0.00"}, only=(2,), colors=["2BB3C0"],
    )  # fmt: skip
    ex = d.get("exceptions") or {}
    groups = [
        dict(g, group=re.sub(r"^\d+\.\s*", "", str(g["group"]))) for g in ex.get("by_group") or []
    ]
    block(
        "15. Exceptions by analytic group and severity",
        "Latest run, in audit-process order.",
        ["Group", "High", "Medium", "Low"],
        [[g["group"], g["high"], g["medium"], g["low"]] for g in groups],
        kind="bar", stacked=True, fmts={1: "#,##0", 2: "#,##0", 3: "#,##0"},
        colors=_SEV_COLORS,
    )  # fmt: skip
    block(
        "16. Amount at risk by analytic group (₹ crore)",
        None,
        ["Group", "Amount at risk (₹ crore)"],
        [[g["group"], round((num(g.get("amount")) or 0) / cr, 2)] for g in groups],
        kind="bar", fmts={1: "#,##0.00"}, colors=["E04F5F"],
    )  # fmt: skip
    block(
        "17. Analytics with the most exceptions",
        None,
        ["Analytic", "High", "Medium", "Low"],
        [[f"{a['ref']} {a.get('title') or ''}".strip(), a["high"], a["medium"], a["low"]]
         for a in ex.get("top_analytics") or []],
        kind="bar", stacked=True, fmts={1: "#,##0", 2: "#,##0", 3: "#,##0"}, colors=_SEV_COLORS,
    )  # fmt: skip
    for i, (key, label) in enumerate((("by_branch", "branch"), ("by_product", "product")), 18):
        block(
            f"{i}. Exceptions by {label}",
            "Loan-level exceptions.",
            [label.title(), "Exceptions", "of which High", "LANs flagged"],
            [[x["k"], x["n"], x["high"], x["lans"]] for x in ex.get(key) or []],
            kind="bar", fmts={1: "#,##0", 2: "#,##0", 3: "#,##0"}, only=(2, 3),
            colors=["1F3864", "E04F5F"],
        )  # fmt: skip
