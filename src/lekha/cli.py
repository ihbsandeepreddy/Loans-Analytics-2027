"""Command line: ``lekha <command>``.

    lekha dictionary build --workbook <xlsx> [--out <yaml>]
    lekha dictionary show [<report>]
    lekha init <engagement>
    lekha ingest <engagement> <file>... --as-on-date YYYY-MM-DD [--report <name>]
                 [--sheet <name>] [--header-row N] [--force]
    lekha standardise <engagement> <load_id>
    lekha status <engagement>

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
    return p


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
