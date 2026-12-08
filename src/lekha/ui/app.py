"""Lekhāparīkṣā dashboards. Start with ``lekha ui <engagement>``.

Pages: engagement home, data readiness, check runs (run, export working papers),
exception explorer (filter, disposition, open a LAN) and portfolio analytics. Every chart
has its table beside it. The app reads the engagement folder only; nothing leaves the
machine.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

from lekha import review
from lekha.checks import run_checks
from lekha.reporting import (
    check_table,
    list_runs,
    load_run,
    write_summary_pdf,
    write_working_papers,
)
from lekha.reporting import portfolio as pf
from lekha.schemas import Disposition
from lekha.storage import Engagement
from lekha.ui import charts

st.set_page_config(page_title="Lekhāparīkṣā", layout="wide")


def _arg_engagement() -> str:
    args = sys.argv[1:]
    if "--engagement" in args:
        return args[args.index("--engagement") + 1]
    return os.environ.get("LEKHA_ENGAGEMENT", "")


# --------------------------------------------------------------------------- state


def _review_stamp(root: str) -> float:
    d = review.dispositions_dir(Engagement(Path(root)))
    return max((p.stat().st_mtime for p in d.glob("*.parquet")), default=0.0)


@st.cache_data(show_spinner=False)
def _runs(root: str, _stamp: float) -> list[dict]:
    return list_runs(root)


@st.cache_data(show_spinner="Loading run...")
def _run(root: str, run_id: str, _review: float):
    run = load_run(root, run_id)
    con = pf.connect(root, refresh=False)
    try:
        exc = pf.exceptions_frame(con, run.exceptions)
    finally:
        con.close()
    return run, pd.DataFrame(check_table(run)), exc


@st.cache_resource(show_spinner="Opening the engagement catalog...")
def _con(root: str, _stamp: float):
    return pf.connect(root, refresh=True)


def _results_stamp(root: str) -> float:
    d = Path(root) / "results"
    return max((p.stat().st_mtime for p in d.glob("run_id=*")), default=0.0)


def _money(v) -> str:
    if v is None or pd.isna(v):
        return "-"
    return f"₹ {float(v) / 1e7:,.2f} cr"


def _with_table(chart, df: pd.DataFrame, label: str = "Show data") -> None:
    st.altair_chart(chart, width="stretch")
    with st.expander(label):
        st.dataframe(df, hide_index=True, width="stretch")


# --------------------------------------------------------------------------- sidebar

root = st.sidebar.text_input("Engagement folder", value=_arg_engagement())
if not root or not (Path(root) / "manifest.json").exists():
    st.title("Lekhāparīkṣā")
    st.info("Enter the path of an engagement folder (one with a manifest.json) in the sidebar.")
    st.stop()
root = str(Path(root).resolve())
E = Engagement(Path(root))
runs = _runs(root, _results_stamp(root))
run_id = None
if runs:
    labels = {
        r["run_id"]: f"{r['created_at']} · {r.get('period_end') or ''} · {r['checks']} checks"
        for r in runs
    }
    run_id = st.sidebar.selectbox("Check run", list(labels), format_func=labels.get)
st.sidebar.caption(f"Engagement: **{E.root.name}**")


def _need_run() -> bool:
    if run_id is None:
        st.warning("No check run yet. Open **Check runs** and run the checks.")
        return False
    return True


# --------------------------------------------------------------------------- pages


def home() -> None:
    st.title("Engagement home")
    if not _need_run():
        return
    run, checks, exc = _run(root, run_id, _review_stamp(root))
    m = run.manifest
    st.caption(
        f"Period {m.get('period_start')} to {m.get('period_end')} · latest tape "
        f"{m.get('as_on_date')} · code {m.get('code_version')}"
    )
    ran = checks[checks.run_status.isin(["Run, no exceptions", "Run, exceptions to review"])]
    c = st.columns(5)
    c[0].metric("Checks run", f"{len(ran)} of {len(checks)}")
    c[1].metric("Exceptions", f"{len(exc):,}")
    c[2].metric("High severity", f"{(exc.severity == 'High').sum():,}")
    c[3].metric("Open", f"{(exc.status == Disposition.OPEN.value).sum():,}")
    c[4].metric(
        "Amount at risk (sum)", _money(exc.amount_at_risk.astype(float).sum() if len(exc) else 0)
    )

    left, right = st.columns(2)
    status = checks.groupby("status").size().reset_index(name="checks")
    with left:
        _with_table(
            charts.ranked_bars(status, "status", "checks", "Checks by status", "Checks"), status
        )
    open_ = exc[exc.status == Disposition.OPEN.value]
    grp = (
        open_.merge(checks[["ref", "group"]], left_on="check_ref", right_on="ref")
        .groupby("group")
        .size()
        .reset_index(name="open")
    )
    with right:
        if len(grp):
            _with_table(
                charts.ranked_bars(grp, "group", "open", "Open exceptions by group", "Exceptions"),
                grp,
            )
        else:
            st.success("No open exceptions.")
    st.subheader("Checks with the most open exceptions")
    top = checks[checks.open > 0].sort_values(["high", "open"], ascending=False).head(15)
    st.dataframe(
        top[
            [
                "ref",
                "title",
                "status",
                "exceptions",
                "high",
                "medium",
                "low",
                "open",
                "amount_at_risk",
            ]
        ],
        hide_index=True,
        width="stretch",
    )


def readiness() -> None:
    st.title("Data readiness")
    st.caption(
        "Each A24 report: received, tapes, rows, rejected rows and missing required columns."
    )
    df = pf.readiness(E)
    c = st.columns(4)
    c[0].metric("Reports received", f"{int(df.received.sum())} of {len(df)}")
    c[1].metric("Rows loaded", f"{int(df.rows.sum()):,}")
    c[2].metric("Rows rejected", f"{int(df.rejected.sum()):,}")
    c[3].metric("Reports with missing required columns", int((df.missing_required != "").sum()))
    show = st.segmented_control(
        "Show", ["All", "Not received", "Issues"], default="All", label_visibility="collapsed"
    )
    if show == "Not received":
        df = df[~df.received]
    elif show == "Issues":
        df = df[(df.rejected > 0) | (df.missing_required != "") | (df.warnings > 0)]
    st.dataframe(df, hide_index=True, width="stretch")


def check_runs() -> None:
    st.title("Check runs")
    with st.form("run"):
        c = st.columns([2, 2, 2, 1])
        sheets = c[0].multiselect("Sheets", ["a20", "a21"], default=["a20"])
        ps = c[1].date_input("Period start (blank = first tape)", value=None)
        pe = c[2].date_input("Period end (blank = latest tape)", value=None)
        go = c[3].form_submit_button("Run checks", type="primary")
    if go:
        with st.spinner("Running checks..."):
            s = run_checks(E, sheets=tuple(sheets) or ("a20",), period_start=ps, period_end=pe)
        st.success(f"Run {s.run_id}: {s.by_status()}")
        st.cache_data.clear()
        st.rerun()
    if not _need_run():
        return
    run, checks, _ = _run(root, run_id, _review_stamp(root))
    xl, pdf = st.columns(2)
    if xl.button("Export working papers (Excel)"):
        with st.spinner("Writing the workbook..."):
            out = write_working_papers(E, run_id)
        xl.download_button(
            "Download " + out.name,
            out.read_bytes(),
            file_name=out.name,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        xl.caption(f"Saved to {out}")
    if pdf.button("Export summary (PDF, with A27 checklist)"):
        try:
            with st.spinner("Writing the PDF..."):
                out = write_summary_pdf(E, run_id)
        except RuntimeError as exc:  # ReportLab not installed
            pdf.error(str(exc))
        else:
            pdf.download_button(
                "Download " + out.name, out.read_bytes(), file_name=out.name, mime="application/pdf"
            )
            pdf.caption(f"Saved to {out}")
    c = st.columns(3)
    groups = c[0].multiselect("Group", sorted(checks.group.unique()))
    statuses = c[1].multiselect("Status", sorted(checks.status.unique()))
    text = c[2].text_input("Search ref or title")
    df = checks
    if groups:
        df = df[df.group.isin(groups)]
    if statuses:
        df = df[df.status.isin(statuses)]
    if text:
        t = text.lower()
        df = df[df.ref.str.lower().str.contains(t) | df.title.str.lower().str.contains(t)]
    st.dataframe(
        df[
            [
                "ref",
                "title",
                "status",
                "population",
                "exceptions",
                "high",
                "medium",
                "low",
                "open",
                "amount_at_risk",
                "automation",
                "parameters",
                "runtime_seconds",
                "message",
            ]
        ],
        hide_index=True,
        width="stretch",
        column_config={
            "amount_at_risk": st.column_config.NumberColumn("Amount at risk", format="localized"),
            "runtime_seconds": st.column_config.NumberColumn("Seconds", format="%.2f"),
        },
    )


def explorer() -> None:
    st.title("Exception explorer")
    if not _need_run():
        return
    run, checks, exc = _run(root, run_id, _review_stamp(root))
    if exc.empty:
        st.success("This run has no exceptions.")
        return
    c = st.columns(4)
    refs = c[0].multiselect("Check", sorted(exc.check_ref.unique()))
    sev = c[1].multiselect("Severity", ["High", "Medium", "Low"])
    disp = c[2].multiselect("Disposition", [d.value for d in Disposition])
    text = c[3].text_input("Entity or LAN contains")
    c = st.columns(3)
    prod = c[0].multiselect("Product", sorted(exc["product"].dropna().unique()))
    br = c[1].multiselect("Branch", sorted(exc["branch"].dropna().unique()))
    dl = c[2].multiselect("Dealer", sorted(exc["dealer"].dropna().unique()))
    df = exc
    for col, vals in (
        ("check_ref", refs),
        ("severity", sev),
        ("status", disp),
        ("product", prod),
        ("branch", br),
        ("dealer", dl),
    ):
        if vals:
            df = df[df[col].isin(vals)]
    if text:
        t = text.upper()
        df = df[df.entity_id.str.upper().str.contains(t) | df.lan.fillna("").str.contains(t)]
    df = df.reset_index(drop=True)
    st.caption(f"{len(df):,} exceptions. Select rows to record a disposition.")
    cols = [
        "check_ref",
        "entity_type",
        "entity_id",
        "severity",
        "amount_at_risk",
        "expected",
        "actual",
        "difference",
        "as_on_date",
        "lan",
        "product",
        "branch",
        "status",
        "reviewer",
        "comment",
        "details",
    ]
    ev = st.dataframe(
        df[cols],
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="multi-row",
        key="exc_table",
        column_config={
            "check_ref": "Check",
            "entity_id": "Entity",
            "amount_at_risk": st.column_config.NumberColumn("Amount at risk", format="localized"),
            "difference": st.column_config.NumberColumn("Difference", format="localized"),
            "as_on_date": st.column_config.DateColumn("As on", format="YYYY-MM-DD"),
            "status": "Disposition",
        },
    )
    picked = df.iloc[ev.selection.rows] if ev.selection.rows else df.iloc[0:0]
    with st.form("disposition", clear_on_submit=True):
        st.markdown(f"**Disposition for {len(picked)} selected exception(s)**")
        c = st.columns([2, 1, 3])
        status = c[0].selectbox(
            "Disposition",
            [d.value for d in Disposition if d != Disposition.OPEN] + [Disposition.OPEN.value],
        )
        who = c[1].text_input("Reviewer initials")
        note = c[2].text_input("Comment")
        if st.form_submit_button("Save", type="primary"):
            if picked.empty:
                st.error("Select at least one exception first.")
            elif not who.strip():
                st.error("Reviewer initials are required.")
            else:
                review.record(
                    E,
                    zip(picked.check_ref, picked.entity_id, strict=True),
                    status,
                    who,
                    note or None,
                    run_id,
                )
                st.cache_data.clear()
                st.rerun()

    st.divider()
    st.subheader("Open a LAN")
    default = picked.lan.dropna().iloc[0] if len(picked.lan.dropna()) else ""
    lan = st.text_input("LAN", value=default)
    if lan:
        con = _con(root, _results_stamp(root))
        prof = pf.loan_profile(con, lan)
        if not prof:
            st.warning(f"{lan} is not in the Loan Master.")
            return
        st.json({k: (str(v) if v is not None else None) for k, v in prof.items()}, expanded=False)
        hist = pf.loan_history(con, lan)
        if len(hist):
            a, b = st.columns(2)
            with a:
                _with_table(
                    charts.history_chart(
                        hist, "outstanding_principal", "Principal outstanding (₹)"
                    ),
                    hist,
                )
            with b:
                st.altair_chart(
                    charts.history_chart(hist, "dpd", "Days past due", ",.0f"), width="stretch"
                )
        st.markdown("**All exceptions on this LAN in the run**")
        st.dataframe(exc[exc.lan == lan][cols], hide_index=True, width="stretch")


def portfolio() -> None:
    st.title("Portfolio analytics")
    con = _con(root, _results_stamp(root))
    aum = pf.aum_trend(con)
    if aum.empty:
        st.warning("No EAD tapes loaded yet.")
        return
    scale = charts.product_scale(list(aum["product"].unique()))
    a, b = st.columns(2)
    with a:
        _with_table(charts.aum_chart(aum, scale), aum)
    with b:
        d = pf.disbursement_trend(con)
        _with_table(charts.disbursement_chart(d, scale), d)
    a, b = st.columns(2)
    with a:
        dpd = pf.dpd_mix(con)
        _with_table(charts.overdue_chart(dpd), dpd.drop(columns="order"))
    with b:
        npa = pf.npa_trend(con)
        _with_table(charts.npa_chart(npa, scale), npa)
    t = pf.tapes(con)
    if len(t) > 1:
        c = st.columns(2)
        start = c[0].selectbox("From tape", t, index=len(t) - 2)
        end = c[1].selectbox("To tape", t, index=len(t) - 1)
        mig = pf.stage_migration(con, start, end)
        _with_table(charts.migration_chart(mig, str(start), str(end)), mig)


_PAGES = [
    (home, "Engagement home", ":material/home:"),
    (readiness, "Data readiness", ":material/fact_check:"),
    (check_runs, "Check runs", ":material/play_circle:"),
    (explorer, "Exception explorer", ":material/search:"),
    (portfolio, "Portfolio analytics", ":material/monitoring:"),
]
_start = os.environ.get("LEKHA_UI_PAGE", "home")  # page to open on (used by tests)
nav = st.navigation(
    [st.Page(fn, title=t, icon=i, default=fn.__name__ == _start) for fn, t, i in _PAGES]
)
nav.run()
