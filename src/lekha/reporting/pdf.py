"""One-file PDF summary of a check run, for the partner file and the closure meeting.

Written once to ``exports/run_id=<run>/summary_<stamp>-<id>.pdf`` with ReportLab (pure
Python, ``pip install -e ".[pdf]"``). Sections:

1. Run facts (engagement, period, latest tape, run id, code version).
2. Headline figures: checks run, checks with exceptions, exceptions, high severity, open,
   amount at risk.
3. Results by procedure group.
4. The checks with the most amount at risk.
5. Checks not run or failed, with the reason.
6. The A27 closure deliverables checklist (see :mod:`lekha.reporting.closure`).
7. Portfolio at the latest tape by product (loans, principal outstanding, gross NPA %).
8. The client files the run read, with their SHA-256 (first 12 characters).

The PDF carries keys and amounts only, never raw PII (it reads Silver and results).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from lekha.reporting.closure import closure_checklist, has_working_papers
from lekha.reporting.results import RunData, _eng, check_table, load_run
from lekha.schemas import CheckStatus
from lekha.storage import Engagement
from lekha.storage.parquet import LayerWriteError

_INK = "#1F2933"
_MUTED = "#616E7C"
_HEAD = "#1F3A5F"
_RULE = "#D9DEE5"
_P = "#E2EFDA"
_O = "#FCE4D6"
_NA = "#EDEDED"


def inr(v: Any, decimals: int = 0) -> str:
    """Indian digit grouping (12,34,56,789)."""
    if v is None:
        return ""
    d = Decimal(str(v)).quantize(Decimal(1).scaleb(-decimals))
    sign = "-" if d < 0 else ""
    s = f"{abs(d):.{decimals}f}"
    whole, _, frac = s.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts) + "," + tail
    return sign + whole + ("." + frac if frac else "")


def crore(v: Any) -> str:
    if v is None:
        return "-"
    x = float(v)
    if abs(x) >= 1e7:
        return f"Rs {x / 1e7:,.2f} cr"
    if abs(x) >= 1e5:
        return f"Rs {x / 1e5:,.2f} lakh"
    return f"Rs {inr(x)}"


def _portfolio(e: Engagement) -> list[tuple]:
    """(product, loans, principal outstanding, gross NPA %) at the latest tape, or []."""
    try:
        import duckdb

        from lekha.checks import sql as sqlkit
        from lekha.storage import refresh_catalog

        refresh_catalog(e)
        con = duckdb.connect(str(e.catalog_path), read_only=True)
        try:
            sqlkit.install(con)
            return con.sql(
                """SELECT coalesce(product_code, '(blank)') AS product, count(*) AS loans,
                          sum(outstanding_principal) AS pos,
                          CAST(coalesce(sum(outstanding_principal) FILTER (WHERE npa_flag), 0)
                               * 100.0 / nullif(sum(outstanding_principal), 0) AS DOUBLE)
                   FROM v_ead
                   WHERE tape = (SELECT max(tape) FROM v_ead)
                     AND coalesce(outstanding_principal, 0) > 0
                   GROUP BY ALL ORDER BY pos DESC"""
            ).fetchall()
        finally:
            con.close()
    except Exception:  # no EAD loaded yet: the section is left out
        return []


def write_summary_pdf(
    engagement: Engagement | str | Path,
    run_id: str | None = None,
    out: Path | None = None,
    top: int = 15,
) -> Path:
    """Write the PDF summary for a run (default: the newest) and return its path."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import (
            KeepTogether,
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )
    except ImportError as exc:  # pragma: no cover - exercised only without the extra
        raise RuntimeError('the PDF summary needs ReportLab: pip install -e ".[pdf]"') from exc

    e = _eng(engagement)
    run: RunData = load_run(e, run_id)
    if out is None:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
        out = e.root / "exports" / f"run_id={run.run_id}" / f"summary_{stamp}.pdf"
    out = Path(out)
    if out.exists():
        raise LayerWriteError(f"{out} already exists; exports are written once")
    out.parent.mkdir(parents=True, exist_ok=True)

    checks = check_table(run)
    m = run.manifest
    ss = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=ss["BodyText"], fontSize=8.5, leading=11, textColor=_INK)
    small = ParagraphStyle("small", parent=body, fontSize=7.5, leading=9.5)
    muted = ParagraphStyle("muted", parent=small, textColor=_MUTED)
    h1 = ParagraphStyle(
        "h1", parent=ss["Heading1"], fontSize=16, leading=20, textColor=_HEAD, alignment=TA_LEFT
    )
    h2 = ParagraphStyle(
        "h2", parent=ss["Heading2"], fontSize=11.5, leading=14, textColor=_HEAD, spaceBefore=8
    )
    tile_v = ParagraphStyle("tv", parent=body, fontSize=13, leading=16, fontName="Helvetica-Bold")

    def grid(data, widths, head=True, align_right=(), zebra=True, extra=()):
        t = Table(data, colWidths=widths, repeatRows=1 if head else 0)
        st = [
            ("FONT", (0, 0), (-1, -1), "Helvetica", 7.5),
            ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor(_INK)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor(_RULE)),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ]
        if head:
            st += [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(_HEAD)),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 7.5),
            ]
        for c in align_right:
            st.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
        if zebra:
            for r in range(2 if head else 1, len(data), 2):
                st.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#F7F9FB")))
        t.setStyle(TableStyle(st + list(extra)))
        return t

    def P(text, style=small):
        # Paragraph reads markup; file names and error messages are plain text.
        return Paragraph(escape(str(text)) if text is not None else "", style)

    story: list = []
    story.append(P("Limited review analytics: run summary", h1))
    facts = [
        ("Engagement", m.get("engagement") or e.root.name),
        ("Period", f"{m.get('period_start')} to {m.get('period_end')}"),
        ("Latest tape", m.get("as_on_date")),
        ("Run", f"{run.run_id} at {m.get('created_at')} UTC"),
        ("Code version", m.get("code_version")),
        ("Generated", datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")),
    ]
    story.append(grid([[P(k, muted), P(v, body)] for k, v in facts], [32 * mm, 150 * mm],
                      head=False, zebra=False))  # fmt: skip

    gap_status = (
        CheckStatus.NOT_RUN.value,
        CheckStatus.NOT_STARTED.value,
        CheckStatus.FAILED.value,
    )
    ran = [c for c in checks if c["run_status"] not in gap_status]
    with_exc = [c for c in checks if (c["exceptions"] or 0) > 0]
    n_exc = sum(int(c["exceptions"] or 0) for c in checks)
    high = sum(int(c["high"] or 0) for c in checks)
    open_ = sum(int(c["open"] or 0) for c in checks)
    risk = sum(float(c["amount_at_risk"] or 0) for c in checks)
    tiles = [
        ("Checks run", f"{len(ran)} of {len(checks)}"),
        ("Checks with exceptions", str(len(with_exc))),
        ("Exceptions", inr(n_exc)),
        ("High severity", inr(high)),
        ("Open (not reviewed)", inr(open_)),
        ("Amount at risk", crore(risk)),
    ]
    story.append(Spacer(1, 4 * mm))
    story.append(
        grid(
            [[P(k, muted) for k, _ in tiles], [P(v, tile_v) for _, v in tiles]],
            [45 * mm] * 6,
            head=False,
            zebra=False,
            extra=[("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor(_RULE))],
        )
    )
    story.append(
        P(
            "Amount at risk is the sum over exceptions as each check defines it; the same "
            "loan can count under several checks, so it is an indicator, not a misstatement.",
            muted,
        )
    )

    # results by group
    groups: dict[str, dict[str, Any]] = {}
    for c in checks:
        g = groups.setdefault(
            f"{c['sheet']} {c['group']}",
            {"n": 0, "clean": 0, "exc": 0, "nr": 0, "fail": 0, "rows": 0, "open": 0, "risk": 0.0},
        )
        g["n"] += 1
        s = c["run_status"]
        g["clean"] += s == CheckStatus.NO_EXCEPTIONS.value
        g["exc"] += s == CheckStatus.EXCEPTIONS.value
        g["nr"] += s in (CheckStatus.NOT_RUN.value, CheckStatus.NOT_STARTED.value)
        g["fail"] += s == CheckStatus.FAILED.value
        g["rows"] += int(c["exceptions"] or 0)
        g["open"] += int(c["open"] or 0)
        g["risk"] += float(c["amount_at_risk"] or 0)
    data = [["Group", "Checks", "Clean", "With exc.", "Not run", "Failed", "Exceptions",
             "Open", "Amount at risk (Rs)"]]  # fmt: skip

    def _order(name: str) -> tuple:
        sheet, _, rest = name.partition(" ")
        num = rest.split(".", 1)[0]
        return (sheet, int(num) if num.isdigit() else 99, rest)

    for name, g in sorted(groups.items(), key=lambda kv: _order(kv[0])):
        data.append([P(name), g["n"], g["clean"], g["exc"], g["nr"], g["fail"], inr(g["rows"]),
                     inr(g["open"]), inr(g["risk"])])  # fmt: skip
    story.append(P("Results by procedure group", h2))
    story.append(grid(data, [92 * mm, 16 * mm, 16 * mm, 18 * mm, 16 * mm, 16 * mm, 22 * mm,
                             20 * mm, 40 * mm], align_right=range(1, 9)))  # fmt: skip

    # top checks by amount at risk
    ranked = sorted(with_exc, key=lambda c: -float(c["amount_at_risk"] or 0))[:top]
    if ranked:
        data = [["Ref", "Procedure", "Exceptions", "High", "Open", "Amount at risk (Rs)",
                 "Status"]]  # fmt: skip
        for c in ranked:
            data.append([c["ref"], P(c["title"]), inr(c["exceptions"]), inr(c["high"]),
                         inr(c["open"]), inr(c["amount_at_risk"]), P(c["status"])])  # fmt: skip
        story.append(P(f"Top {len(ranked)} checks by amount at risk", h2))
        story.append(grid(data, [16 * mm, 95 * mm, 22 * mm, 16 * mm, 18 * mm, 38 * mm,
                                 50 * mm], align_right=(2, 3, 4, 5)))  # fmt: skip

    # not run / failed
    gaps = [c for c in checks if c["run_status"] in gap_status]
    if gaps:
        data = [["Ref", "Procedure", "Status", "Reason"]]
        for c in gaps:
            data.append([c["ref"], P(c["title"]), P(c["run_status"]), P(c["message"])])
        story.append(P("Checks not run or failed", h2))
        story.append(grid(data, [16 * mm, 70 * mm, 40 * mm, 129 * mm]))

    # A27 closure
    rows = closure_checklist(run, working_papers=has_working_papers(e.root, run.run_id))
    keys = ("working_paper", "data_status", "analytics", "ind_as", "toc_tod", "sample_docs",
            "status")  # fmt: skip
    data = [["No.", "Particulars", "Working Paper", "Data Status", "Analytics", "Ind AS",
             "TOC & TOD", "Sample Docs", "Status", "Analytics basis"]]  # fmt: skip
    extra = []
    fills = {"P": _P, "O": _O, "N/A": _NA}
    for i, r in enumerate(rows, start=1):
        data.append([r["sl"], P(r["particulars"])] + [r[k] for k in keys] + [P(r["basis"], muted)])
        for j, k in enumerate(keys, start=2):
            extra.append(("BACKGROUND", (j, i), (j, i), colors.HexColor(fills[r[k]])))
    extra.append(("ALIGN", (2, 0), (8, -1), "CENTER"))
    story.append(
        KeepTogether(
            [
                P("Closure deliverables checklist (A27)", h2),
                P(
                    "P = done, O = open. Working Paper, Data Status and Analytics come from this "
                    "run; Ind AS, TOC & TOD and Sample Docs are signed off by the auditor.",
                    muted,
                ),
                Spacer(1, 2 * mm),
                grid(
                    data,
                    [
                        9 * mm,
                        58 * mm,
                        19 * mm,
                        17 * mm,
                        16 * mm,
                        13 * mm,
                        17 * mm,
                        18 * mm,
                        13 * mm,
                        85 * mm,
                    ],
                    zebra=False,
                    extra=extra,
                ),  # fmt: skip
            ]
        )
    )

    # portfolio
    port = _portfolio(e)
    if port:
        tot_pos = sum(float(p[2] or 0) for p in port)
        data = [["Product", "Loans", "Principal outstanding (Rs)", "Share", "Gross NPA %"]]
        for prod, loans, pos, npa in port:
            share = float(pos or 0) * 100 / tot_pos if tot_pos else 0
            data.append([prod, inr(loans), inr(pos), f"{share:.1f}%",
                         "" if npa is None else f"{npa:.2f}%"])  # fmt: skip
        story.append(P(f"Portfolio at the latest tape ({m.get('as_on_date')})", h2))
        story.append(grid(data, [40 * mm, 25 * mm, 50 * mm, 22 * mm, 25 * mm],
                          align_right=(1, 2, 3, 4)))  # fmt: skip

    # data received
    loads = sorted(m.get("loads") or [], key=lambda x: (x["report"], x["as_on_date"]))
    if loads:
        data = [["Report", "Tape", "Rows", "Rejected", "File", "SHA-256"]]
        for ld in loads:
            data.append([P(ld["report"]), ld["as_on_date"], inr(ld["rows_silver"]),
                         inr(ld["rows_rejected"]), P(ld["source_name"]),
                         (ld["sha256"] or "")[:12]])  # fmt: skip
        story.append(P("Client files read by this run", h2))
        story.append(grid(data, [60 * mm, 22 * mm, 20 * mm, 18 * mm, 105 * mm, 28 * mm],
                          align_right=(2, 3)))  # fmt: skip

    def _footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor(_MUTED))
        canvas.drawString(12 * mm, 7 * mm, f"Confidential audit working paper - run {run.run_id}")
        canvas.drawRightString(doc.pagesize[0] - 12 * mm, 7 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        str(out),
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=14 * mm,
        title=f"Run summary {run.run_id}",
        author="Lekhaparikska",
    )
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return out
