"""Command line: ``lekha <command>``.

    lekha dictionary build --workbook <xlsx> [--out <yaml>]
    lekha dictionary show [<report>]
    lekha init <engagement>
    lekha ingest <engagement> <file>... --as-on-date YYYY-MM-DD [--report <name>]
                 [--sheet <name>] [--header-row N] [--force]
    lekha standardise <engagement> <load_id>
    lekha status <engagement>
    lekha check list [--sheet a20|a21]
    lekha check run <engagement> [--refs DCI-03,CR-01] [--sheet a20|a21]
                    [--period-start YYYY-MM-DD] [--period-end YYYY-MM-DD]
    lekha export <engagement> [--run-id ID] [--out <xlsx>] [--max-rows N]
    lekha demo <engagement> [--loans 1000] [--seed 2027]   (synthetic book, no client data)
    lekha summary <engagement> [--run-id ID] [--out <pdf>]   (needs: pip install -e ".[pdf]")
    lekha ui <engagement> [--port 8501]          (needs: pip install -e ".[ui]")

The PII key for tokenisation is read from the ``LEKHA_PII_KEY`` environment variable.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from lekha.dictionary import DEFAULT_PATH, load_dictionary
from lekha.dictionary.builder import read_workbook, write_yaml
from lekha.intake import ingest_file, pii_key_from_env, restandardise
from lekha.storage import Engagement, Manifest


def _cmd_dictionary_build(a: argparse.Namespace) -> int:
    d = read_workbook(a.workbook)
    out = write_yaml(d, a.out)
    cols = sum(len(r.columns) for r in d.reports)
    print(
        f"{out}: {len(d.reports)} reports, {cols} column rows, "
        f"{len(d.standard_columns)} standard columns"
    )
    return 0


def _cmd_dictionary_show(a: argparse.Namespace) -> int:
    d = load_dictionary()
    if not a.report:
        for r in d.reports:
            print(f"{r.slug:32} {len(r.columns):3} cols  key={','.join(r.key_columns)}")
        return 0
    r = d.report(a.report)
    print(f"{r.name} ({r.slug}): {r.purpose}")
    for c in r.columns:
        flags = c.required.value + (" PII" if c.pii else "")
        print(
            f"  {c.name:32} {c.data_type.value:8} {c.physical_type:14} {flags:8} "
            f"{', '.join(c.aliases)}"
        )
    return 0


def _cmd_init(a: argparse.Namespace) -> int:
    e = Engagement.create(a.engagement)
    print(f"engagement folder ready: {e.root}")
    return 0


def _print_load(rec) -> None:
    print(
        f"{rec.load_id}  {rec.report}  {rec.as_on_date}  {rec.status}  "
        f"bronze={rec.rows_bronze} silver={rec.rows_silver} rejected={rec.rows_rejected} "
        f"dup_keys={rec.duplicate_keys}"
    )
    for w in rec.warnings:
        print(f"    ! {w}")


def _cmd_ingest(a: argparse.Namespace) -> int:
    e = Engagement.create(a.engagement)
    key = pii_key_from_env()
    for f in a.files:
        rec = ingest_file(
            e,
            f,
            date.fromisoformat(a.as_on_date),
            report=a.report,
            sheet=a.sheet,
            header_row=a.header_row,
            pii_key=key,
            force=a.force,
        )
        print(f"{Path(f).name}:")
        _print_load(rec)
    return 0


def _cmd_standardise(a: argparse.Namespace) -> int:
    e = Engagement(Path(a.engagement).resolve())
    _print_load(restandardise(e, a.load_id, pii_key=pii_key_from_env()))
    return 0


def _cmd_status(a: argparse.Namespace) -> int:
    e = Engagement(Path(a.engagement).resolve())
    m = Manifest.read(e)
    loads = m.current_loads()
    if not loads:
        print("no loads yet")
    for rec in loads:
        _print_load(rec)
    received = {r.report for r in loads}
    missing = [r.slug for r in load_dictionary().reports if r.slug not in received]
    print(f"\n{len(received)} reports received, {len(missing)} not received")
    return 0


def _sheets(a: argparse.Namespace) -> tuple[str, ...]:
    return tuple(a.sheet) if a.sheet else ("a20", "a21")


def _cmd_check_list(a: argparse.Namespace) -> int:
    from lekha.checks import load_catalog

    for ref, s in load_catalog(sheets=_sheets(a)).items():
        print(f"{ref:8} {s.impl_status:12} {s.impl_kind:7} {s.title}")
    return 0


def _cmd_check_run(a: argparse.Namespace) -> int:
    from lekha.checks import run_checks

    refs = [r.strip() for r in a.refs.split(",") if r.strip()] if a.refs else None
    s = run_checks(
        a.engagement,
        refs,
        sheets=_sheets(a),
        period_start=date.fromisoformat(a.period_start) if a.period_start else None,
        period_end=date.fromisoformat(a.period_end) if a.period_end else None,
    )
    for ref, r in s.results.items():
        line = f"{ref:8} {r.status.value:30} {r.exception_count:6}"
        if r.message:
            line += "  " + r.message.splitlines()[0][:120]
        print(line)
    counts = ", ".join(f"{k}: {v}" for k, v in s.by_status().items())
    print(f"\nrun {s.run_id}: {counts}\nresults: {s.results_dir}")
    return 1 if any(r.status.value == "Run failed" for r in s.results.values()) else 0


def _cmd_export(a: argparse.Namespace) -> int:
    from lekha.reporting import write_working_papers

    out = write_working_papers(
        a.engagement, a.run_id, Path(a.out) if a.out else None, max_rows=a.max_rows
    )
    print(f"working papers: {out}")
    return 0


def _cmd_summary(a: argparse.Namespace) -> int:
    from lekha.reporting import write_summary_pdf

    out = write_summary_pdf(a.engagement, a.run_id, Path(a.out) if a.out else None)
    print(f"summary: {out}")
    return 0


def _cmd_demo(a: argparse.Namespace) -> int:
    """Generate a synthetic loan book, load it, run the A20 checks and export the papers."""
    repo_synth = Path(__file__).resolve().parents[2] / "synthetic"
    if repo_synth.is_dir() and str(repo_synth) not in sys.path:
        sys.path.insert(0, str(repo_synth))
    try:
        from lekha_synth.config import Config
        from lekha_synth.generate import generate
    except ImportError as exc:
        print(f"the demo needs the repository's synthetic/ folder and its requirements: {exc}")
        return 2
    from lekha.checks import run_checks
    from lekha.checks.golden import ingest_synthetic
    from lekha.reporting import write_working_papers

    e = Engagement.create(a.engagement)
    book = e.root.parent / f"{e.root.name}-synthetic-book"
    print(f"generating {a.loans:,} synthetic loans into {book} ...")
    generate(Config(n_loans=a.loans, seed=a.seed, plant=True), book)
    print("loading the client files ...")
    recs = ingest_synthetic(book, e, b"synthetic-demo-key")
    bad = [r for r in recs if r.status != "silver"]
    print(f"{len(recs)} files loaded, {len(bad)} not standardised")
    print("running the A20 checks ...")
    s = run_checks(e, sheets=("a20",))
    print(f"run {s.run_id}: {s.by_status()}")
    print(f"working papers: {write_working_papers(e, s.run_id)}")
    try:
        from lekha.reporting import write_summary_pdf

        print(f"summary: {write_summary_pdf(e, s.run_id)}")
    except RuntimeError as exc:
        print(f"PDF skipped: {exc}")
    print(f"planted answers: {book / 'truth' / 'anomalies.csv'}")
    print(f"next: lekha ui {e.root}")
    return 0


def _cmd_ui(a: argparse.Namespace) -> int:
    import subprocess

    app = Path(__file__).resolve().parent / "ui" / "app.py"
    cmd = [
        sys.executable, "-m", "streamlit", "run", str(app),
        "--server.port", str(a.port), "--server.address", "localhost",
        "--browser.gatherUsageStats", "false",
        "--", "--engagement", str(Path(a.engagement).resolve()),
    ]  # fmt: skip
    return subprocess.call(cmd)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="lekha", description="Lekhāparīkṣā loans analytics")
    sub = p.add_subparsers(dest="cmd", required=True)

    dct = sub.add_parser("dictionary", help="A24/A25 dictionary").add_subparsers(
        dest="sub", required=True
    )
    b = dct.add_parser("build", help="rebuild dictionary.yaml from the workbook")
    b.add_argument("--workbook", required=True)
    b.add_argument("--out", default=str(DEFAULT_PATH))
    b.set_defaults(fn=_cmd_dictionary_build)
    s = dct.add_parser("show", help="list reports, or one report's columns")
    s.add_argument("report", nargs="?")
    s.set_defaults(fn=_cmd_dictionary_show)

    i = sub.add_parser("init", help="create an engagement folder")
    i.add_argument("engagement")
    i.set_defaults(fn=_cmd_init)

    g = sub.add_parser("ingest", help="load client files into Landing, Bronze and Silver")
    g.add_argument("engagement")
    g.add_argument("files", nargs="+")
    g.add_argument("--as-on-date", required=True, help="tape date, YYYY-MM-DD")
    g.add_argument("--report", help="A24 report name or slug (else detected)")
    g.add_argument("--sheet")
    g.add_argument("--header-row", type=int)
    g.add_argument("--force", action="store_true", help="reload even if already loaded")
    g.set_defaults(fn=_cmd_ingest)

    r = sub.add_parser("standardise", help="rebuild Silver for a load after mapping edits")
    r.add_argument("engagement")
    r.add_argument("load_id")
    r.set_defaults(fn=_cmd_standardise)

    st = sub.add_parser("status", help="show current loads")
    st.add_argument("engagement")
    st.set_defaults(fn=_cmd_status)

    chk = sub.add_parser("check", help="audit checks (A20 / A21)").add_subparsers(
        dest="sub", required=True
    )
    cl = chk.add_parser("list", help="list the check catalog")
    cl.add_argument("--sheet", action="append", choices=["a20", "a21"])
    cl.set_defaults(fn=_cmd_check_list)
    cr = chk.add_parser("run", help="run checks and write a Results run")
    cr.add_argument("engagement")
    cr.add_argument("--refs", help="comma-separated check refs (default: all)")
    cr.add_argument("--sheet", action="append", choices=["a20", "a21"])
    cr.add_argument("--period-start")
    cr.add_argument("--period-end")
    cr.set_defaults(fn=_cmd_check_run)

    ex = sub.add_parser("export", help="write the Excel working papers for a run")
    ex.add_argument("engagement")
    ex.add_argument("--run-id", help="default: the newest run")
    ex.add_argument("--out", help="output .xlsx (default: exports/run_id=<id>/)")
    ex.add_argument("--max-rows", type=int, default=50_000, help="rows per tab")
    ex.set_defaults(fn=_cmd_export)

    dm = sub.add_parser("demo", help="try everything on a synthetic book (no client data)")
    dm.add_argument("engagement")
    dm.add_argument("--loans", type=int, default=1000, help="at least 1,000")
    dm.add_argument("--seed", type=int, default=2027)
    dm.set_defaults(fn=_cmd_demo)

    sm = sub.add_parser("summary", help="write the PDF run summary with the A27 checklist")
    sm.add_argument("engagement")
    sm.add_argument("--run-id", help="default: the newest run")
    sm.add_argument("--out", help="output .pdf (default: exports/run_id=<id>/)")
    sm.set_defaults(fn=_cmd_summary)

    u = sub.add_parser("ui", help="open the dashboards (Streamlit, local only)")
    u.add_argument("engagement")
    u.add_argument("--port", type=int, default=8501)
    u.set_defaults(fn=_cmd_ui)
    return p


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
