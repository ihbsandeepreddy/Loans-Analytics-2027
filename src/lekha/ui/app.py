"""Lekhāparīkṣā dashboards: the whole audit workflow in the browser.

Start with ``python -m lekha ui`` (or ``start-lekha.bat`` on Windows). Pages:

* **Start** - choose or create an engagement, try a synthetic book, see where files go.
* **Load data** - upload client files (or pick a folder) with the tape date and PII key.
* **Column mapping** - confirm or correct how client headers map to A25 names.
* **Data readiness** - what was received, rejected rows, missing columns.
* **Run checks** - run the analytics with a progress bar.
* **Exception explorer** - filter, record dispositions, open a LAN.
* **Portfolio analytics** - principal outstanding, disbursements, DPD, NPA, migration.
* **Outputs** - export the analytics workbook (with CSVs) and the PDF summary.

Everything stays in the engagement folder on this computer.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

from lekha import review, workflow
from lekha.checks import run_checks
from lekha.dictionary import load_dictionary
from lekha.reporting import (
    check_table,
    list_runs,
    load_run,
    write_summary_pdf,
    write_working_papers,
)
from lekha.reporting import portfolio as pf
from lekha.schemas import Disposition
from lekha.storage import Engagement, Manifest
from lekha.ui import charts

st.set_page_config(page_title="Lekhāparīkṣā", layout="wide")


def _arg(name: str, env: str) -> str:
    args = sys.argv[1:]
    if name in args and args.index(name) + 1 < len(args):
        return args[args.index(name) + 1]
    return os.environ.get(env, "")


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

_arg_eng = _arg("--engagement", "LEKHA_ENGAGEMENT")
if "workspace" not in st.session_state:
    st.session_state.workspace = (
        str(Path(_arg_eng).resolve().parent)
        if _arg_eng
        else (_arg("--workspace", "LEKHA_HOME") or str(workflow.default_workspace()))
    )
    st.session_state.engagement = Path(_arg_eng).resolve().name if _arg_eng else None

st.sidebar.text_input(
    "Workspace folder", key="workspace", help="Engagement folders live here, one per review."
)
_engs = [p.name for p in workflow.list_engagements(st.session_state.workspace)]
if st.session_state.get("engagement") not in _engs:
    st.session_state.engagement = _engs[0] if _engs else None
if _engs:
    st.sidebar.selectbox("Engagement", _engs, key="engagement")
else:
    st.sidebar.info("No engagements yet: create one on **Start**.")

E: Engagement | None = None
root: str | None = None
if st.session_state.get("engagement"):
    E = Engagement.create(
        Path(st.session_state.workspace).expanduser() / st.session_state.engagement
    )
    root = str(E.root)

st.sidebar.text_input(
    "PII key (this engagement)",
    type="password",
    key="pii_text",
    help="Used to tokenise PAN, Aadhaar, names, phones and account numbers. Use the same "
    "key for every load of an engagement. It is kept only for this browser session.",
)
PII_KEY: bytes | None = (
    workflow.key_bytes(st.session_state.pii_text) if st.session_state.get("pii_text") else None
)
if E is not None:
    _ks = workflow.key_status(E, PII_KEY)
    st.sidebar.caption(
        {
            "none": "No PII key entered: files with PII columns cannot be loaded.",
            "new": "Key will be remembered (as a check value) at the first load.",
            "match": ":green[Key matches this engagement.]",
            "mismatch": ":red[This is not the key this engagement was loaded with.]",
        }[_ks]
    )

runs: list[dict] = []
run_id = None
if root and (Path(root) / "manifest.json").exists():
    runs = _runs(root, _results_stamp(root))
if runs:
    labels = {
        r["run_id"]: f"{r['created_at']} · {r.get('period_end') or ''} · {r['checks']} checks"
        for r in runs
    }
    run_id = st.sidebar.selectbox("Check run", list(labels), format_func=labels.get)


def _need_engagement() -> bool:
    if E is None:
        st.info("Choose an engagement in the sidebar, or create one on **Start**.")
        return False
    return True


def _need_run() -> bool:
    if not _need_engagement():
        return False
    if run_id is None:
        st.warning("No check run yet. Load data, then open **Run checks**.")
        return False
    return True


# --------------------------------------------------------------------------- setup pages


def start() -> None:
    st.title("Start")
    st.markdown(
        "**Workflow:** 1. create an engagement · 2. enter the PII key (sidebar) · "
        "3. **Load data** · 4. confirm **Column mapping** if asked · 5. **Run checks** · "
        "6. review in **Exception explorer** · 7. download from **Outputs**."
    )
    a, b = st.columns(2)
    with a, st.form("new_engagement", clear_on_submit=True):
        st.subheader("New engagement")
        name = st.text_input("Name", placeholder="ltf-q3-fy27")
        if st.form_submit_button("Create", type="primary"):
            try:
                e = workflow.create_engagement(st.session_state.workspace, name)
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.session_state.engagement = e.root.name
                st.rerun()
    with b, st.form("demo"):
        st.subheader("Try with a synthetic book")
        st.caption(
            "Generates made-up loans with planted exceptions (no client data), loads them "
            "and runs the 142 analytics. Takes about a minute."
        )
        dname = st.text_input("Engagement name", value="demo")
        loans = st.number_input("Loans", min_value=1000, max_value=20000, value=1000, step=500)
        if st.form_submit_button("Create demo engagement"):
            try:
                with st.status("Building the demo...", expanded=True) as box:
                    e, s = workflow.run_demo(
                        st.session_state.workspace, dname, int(loans), progress=box.write
                    )
                    box.update(label=f"Demo ready: {s.by_status()}", state="complete")
            except Exception as exc:  # noqa: BLE001 - shown to the user
                st.error(f"Demo failed: {exc}")
            else:
                st.session_state.engagement = e.root.name
                st.cache_data.clear()
                st.rerun()
    if E is None:
        return
    st.subheader(f"Where files go for **{E.root.name}**")
    st.dataframe(
        pd.DataFrame(
            [
                ("Engagement folder", E.root, "everything for this review"),
                ("Client files as received", E.root / "landing", "copied here on load"),
                ("Raw tables", E.root / "bronze", "as read from the files"),
                ("Standardised tables", E.root / "silver", "A25 names, typed, PII tokenised"),
                ("Header mappings", E.mappings_dir, "edited on Column mapping"),
                ("Check results", E.root / "results", "one folder per run"),
                ("Exports (Excel, CSV, PDF)", E.root / "exports", "download them on Outputs"),
            ],
            columns=["What", "Folder", "Note"],
        ).astype(str),
        hide_index=True,
        width="stretch",
    )


def _report_names() -> list[str]:
    return [r.name for r in load_dictionary().reports]


def _outcomes(outs: list[workflow.LoadOutcome]) -> None:
    ok = [o for o in outs if o.ok]
    if ok:
        st.success(f"{len(ok)} of {len(outs)} file(s) loaded.")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "file": o.file,
                        "report": o.record.report,
                        "tape": o.record.as_on_date,
                        "status": o.record.status,
                        "rows": o.record.rows_silver,
                        "rejected": o.record.rows_rejected,
                        "warnings": "; ".join(o.record.warnings),
                    }
                    for o in ok
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        if any(o.record.status == "needs_mapping" for o in ok):
            st.warning("Some files need their key columns mapped: open **Column mapping**.")
    for o in outs:
        if not o.ok:
            hint = f" Best matches: {', '.join(o.candidates)}." if o.candidates else ""
            st.error(f"**{o.file}**: {o.error}{hint} Pick the report below and load it again.")


def _load_form(key: str):
    c = st.columns([1, 2, 1, 1])
    tape = c[0].date_input("Tape (as-on) date", value=None, key=f"{key}_tape")
    rep = c[1].selectbox("Report", ["Detect automatically", *_report_names()], key=f"{key}_report")
    sheet = c[2].text_input("Sheet (Excel, optional)", key=f"{key}_sheet")
    hdr = c[3].number_input("Header row (optional)", 0, 1000, 0, key=f"{key}_hdr")
    force = st.checkbox("Reload even if this exact file was loaded before", key=f"{key}_force")
    opts = {
        "report": None if rep == "Detect automatically" else rep,
        "sheet": sheet or None,
        "header_row": int(hdr) or None,
        "pii_key": PII_KEY,
        "force": force,
    }
    return tape, opts


def _ready_to_load(tape) -> bool:
    if tape is None:
        st.error("Enter the tape (as-on) date of these files.")
        return False
    if PII_KEY and not workflow.check_pii_key(E, PII_KEY):
        st.error("The PII key does not match this engagement. Check the key in the sidebar.")
        return False
    return True


def load_data() -> None:
    st.title("Load data")
    if not _need_engagement():
        return
    st.caption(
        "CSV, TXT, TSV or XLSX (save .xls as .xlsx). Load one tape date at a time; the report "
        "and header row are detected and headers are mapped to A25 names."
    )
    up, folder = st.tabs(["Upload files", "Files in a folder on this computer"])
    with up:
        files = st.file_uploader(
            "Client files",
            type=[s.lstrip(".") for s in sorted(workflow.SUPPORTED_SUFFIXES)],
            accept_multiple_files=True,
        )
        tape, opts = _load_form("up")
        if st.button("Load uploaded files", type="primary", disabled=not files):
            if _ready_to_load(tape):
                with st.spinner(f"Loading {len(files)} file(s)..."):
                    outs = workflow.ingest_uploads(
                        E, [(f.name, f.getvalue()) for f in files], tape, **opts
                    )
                st.cache_data.clear()
                st.cache_resource.clear()
                _outcomes(outs)
    with folder:
        path = st.text_input("Folder path", placeholder=r"C:\Users\me\Client files\Dec-2026")
        found = workflow.folder_files(path) if path else []
        if path and not found:
            st.warning("No CSV, TXT, TSV or XLSX files directly in that folder.")
        picked = st.multiselect("Files", [p.name for p in found], default=[p.name for p in found])
        tape2, opts2 = _load_form("dir")
        if st.button("Load selected files", type="primary", disabled=not picked):
            if _ready_to_load(tape2):
                paths = [p for p in found if p.name in picked]
                bar = st.progress(0.0)
                outs = []
                for i, p in enumerate(paths, start=1):
                    bar.progress(i / len(paths), text=f"Loading {p.name}")
                    outs += workflow.ingest_paths(E, [p], tape2, **opts2)
                st.cache_data.clear()
                st.cache_resource.clear()
                _outcomes(outs)
    st.subheader("Loaded so far")
    _loads_table()


def _loads_table() -> None:
    loads = Manifest.read(E).current_loads() if E else []
    if not loads:
        st.info("Nothing loaded yet.")
        return
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "report": r.report,
                    "tape": r.as_on_date,
                    "file": r.source_name,
                    "status": r.status,
                    "rows": r.rows_silver,
                    "rejected": r.rows_rejected,
                    "duplicate keys": r.duplicate_keys,
                    "missing required": ", ".join(r.missing_required),
                    "warnings": "; ".join(r.warnings),
                    "loaded at": r.loaded_at,
                }
                for r in sorted(loads, key=lambda x: (x.report, x.as_on_date))
            ]
        ),
        hide_index=True,
        width="stretch",
    )


_IGNORE = "(ignore this column)"
_METHOD_NOTE = {
    "exact": "matched",
    "confirmed": "confirmed",
    "ignored": "ignored",
    "fuzzy": "suggestion: please confirm",
    "conflict": "two headers for one column: pick one",
    "other_report": "belongs to another report",
    "unmapped": "no match",
}


def mapping() -> None:
    st.title("Column mapping")
    if not _need_engagement():
        return
    loads = Manifest.read(E).current_loads()
    if not loads:
        st.info("Load data first.")
        return
    d = load_dictionary()
    by_report: dict[str, list] = {}
    for r in loads:
        by_report.setdefault(r.report, []).append(r)

    def _label(slug: str) -> str:
        recs = by_report[slug]
        attention = sum(m.method in ("fuzzy", "conflict", "unmapped") for m in recs[-1].mapping)
        flag = " · needs mapping" if any(x.status == "needs_mapping" for x in recs) else ""
        return f"{d.report(slug).name} ({attention} to review{flag})"

    def _todo(slug: str) -> tuple:
        recs = by_report[slug]
        n = sum(m.method in ("fuzzy", "conflict", "unmapped") for m in recs[-1].mapping)
        return (not any(x.status == "needs_mapping" for x in recs), -n, slug)

    slugs = sorted(by_report, key=_todo)
    slug = st.selectbox("Report", slugs, format_func=_label)
    spec = d.report(slug)
    rec = sorted(by_report[slug], key=lambda x: x.loaded_at)[-1]
    st.caption(
        f"Latest file: {rec.source_name} (tape {rec.as_on_date}). Choose the A25 column for "
        "each client header; saving applies it to every loaded tape of this report. "
        f"Key columns: {', '.join(spec.key_columns)}."
    )
    options = ["", _IGNORE] + [c.name for c in spec.columns]
    rows = [
        {
            "client header": m.source,
            "status": _METHOD_NOTE.get(m.method, m.method),
            "use as": (
                m.standard
                if m.method in ("exact", "confirmed", "fuzzy") and m.standard
                else (_IGNORE if m.method == "ignored" else "")
            ),
            "_orig": m.standard if m.method in ("exact", "confirmed") else None,
            "_method": m.method,
        }
        for m in rec.mapping
    ]
    df = pd.DataFrame(rows)
    done = df._method.isin(["exact", "confirmed", "ignored"])
    n_review = int((~done).sum())
    mapped = {m.standard for m in rec.mapping if m.method in ("exact", "confirmed") and m.standard}
    not_in_file = [c.name for c in spec.columns if c.name not in mapped]
    c = st.columns(4)
    c[0].metric("Headers in the file", len(df))
    c[1].metric("Mapped to A25", len(mapped))
    c[2].metric("To review", n_review)
    c[3].metric("A25 columns not in the file", len(not_in_file))
    if n_review == 0:
        st.success("Every header of this report is mapped. You can still change any of them below.")
    only = st.toggle("Show only headers to review", value=n_review > 0, key=f"only_{slug}")
    view = df[~done] if only else df
    edited = st.data_editor(
        view[["client header", "status", "use as"]],
        hide_index=True,
        width="stretch",
        disabled=["client header", "status"],
        column_config={
            "use as": st.column_config.SelectboxColumn("Use as (A25 column)", options=options)
        },
        key=f"map_{slug}",
    )
    if rec.missing_required:
        st.warning(f"Required columns not found: {', '.join(rec.missing_required)}")
    if not_in_file:
        with st.expander(f"A25 columns of {spec.name} not in this file ({len(not_in_file)})"):
            st.write(", ".join(not_in_file))
    if st.button("Save mapping and rebuild", type="primary"):
        updates: dict[str, str | None] = {}
        for i, row in edited.iterrows():
            orig = view.loc[i]
            choice = row["use as"] or ""
            if choice == _IGNORE:
                if orig._method != "ignored":
                    updates[row["client header"]] = None
            elif choice and (choice != orig._orig or orig._method not in ("exact", "confirmed")):
                updates[row["client header"]] = choice
        if not updates:
            st.info("No changes to save.")
            return
        try:
            with st.spinner("Rebuilding the standardised tables..."):
                recs = workflow.confirm_mappings(E, slug, updates, pii_key=PII_KEY)
        except Exception as exc:  # noqa: BLE001 - shown to the user
            st.error(str(exc))
        else:
            st.cache_data.clear()
            st.cache_resource.clear()
            st.success(
                f"Saved {len(updates)} mapping(s); rebuilt {len(recs)} load(s): "
                + ", ".join(f"{r.as_on_date} {r.status}" for r in recs)
            )


# --------------------------------------------------------------------------- analytics pages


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
    if not _need_engagement():
        return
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
    st.subheader("Loaded files")
    _loads_table()


def check_runs() -> None:
    st.title("Run checks")
    if not _need_engagement():
        return
    with st.form("run"):
        c = st.columns([2, 2, 2, 1])
        sheets = c[0].multiselect("Sheets", ["a20", "a21"], default=["a20", "a21"])
        ps = c[1].date_input("Period start (blank = first tape)", value=None)
        pe = c[2].date_input("Period end (blank = latest tape)", value=None)
        go = c[3].form_submit_button("Run checks", type="primary")
    if go:
        bar = st.progress(0.0, text="Starting...")

        def _tick(done: int, total: int, ref: str) -> None:
            bar.progress(done / max(total, 1), text=f"{done} of {total} checks · running {ref}")

        s = run_checks(
            E, sheets=tuple(sheets) or ("a20",), period_start=ps, period_end=pe, progress=_tick
        )
        bar.progress(1.0, text="Done")
        st.success(f"Run {s.run_id}: {s.by_status()}")
        st.cache_data.clear()
        st.rerun()
    if not _need_run():
        return
    run, checks, _ = _run(root, run_id, _review_stamp(root))
    st.caption("Export the analytics workbook and the PDF summary on **Outputs**.")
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
    if not _need_engagement():
        return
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


def outputs() -> None:
    st.title("Outputs")
    if not _need_engagement():
        return
    st.caption(f"Files are saved in {E.root / 'exports'} and are never overwritten.")
    if run_id is not None:
        xl, pdf = st.columns(2)
        if xl.button("Export analytics workbook (Excel + CSV)", type="primary"):
            with st.spinner("Writing the workbook..."):
                out = write_working_papers(E, run_id)
            xl.success(f"Saved {out.name}")
        if pdf.button("Export summary (PDF)", type="primary"):
            try:
                with st.spinner("Writing the PDF..."):
                    out = write_summary_pdf(E, run_id)
            except RuntimeError as exc:  # ReportLab not installed
                pdf.error(str(exc))
            else:
                pdf.success(f"Saved {out.name}")
    else:
        st.warning("No check run yet: run the checks first.")
    files = workflow.list_exports(E)
    if not files:
        st.info("No exports yet.")
        return
    st.subheader("Exported files")
    for i, f in enumerate(files):
        c = st.columns([4, 2, 1])
        c[0].markdown(f"**{f.name}**  \n:gray[{f.parent.name}]")
        if f.is_dir():  # the exception CSVs: download as one zip
            import io
            import zipfile

            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                for x in sorted(f.glob("*.csv")):
                    z.write(x, x.name)
            c[1].caption(f"{buf.tell() / 1024:,.0f} KB zipped")
            c[2].download_button(
                "Download", buf.getvalue(), file_name=f.name + ".zip", key=f"dl{i}"
            )
            continue
        c[1].caption(f"{f.stat().st_size / 1024:,.0f} KB")
        mime = (
            "application/pdf"
            if f.suffix.lower() == ".pdf"
            else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        c[2].download_button("Download", f.read_bytes(), file_name=f.name, mime=mime, key=f"dl{i}")


_PAGES = {
    "Setup": [
        (start, "Start", ":material/rocket_launch:"),
        (load_data, "Load data", ":material/upload_file:"),
        (mapping, "Column mapping", ":material/table_edit:"),
        (readiness, "Data readiness", ":material/fact_check:"),
    ],
    "Analytics": [
        (check_runs, "Run checks", ":material/play_circle:"),
        (home, "Engagement home", ":material/home:"),
        (explorer, "Exception explorer", ":material/search:"),
        (portfolio, "Portfolio analytics", ":material/monitoring:"),
    ],
    "Outputs": [(outputs, "Outputs", ":material/download:")],
}
_start = os.environ.get("LEKHA_UI_PAGE", "start")  # page to open on (used by tests)
nav = st.navigation(
    {
        sec: [st.Page(fn, title=t, icon=i, default=fn.__name__ == _start) for fn, t, i in items]
        for sec, items in _PAGES.items()
    }
)
nav.run()
