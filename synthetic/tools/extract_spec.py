"""Extract the A20/A21/A24/A25 sheets of the audit-program workbook into JSON.

The generator reads only the JSON copies in ``lekha_synth/spec`` so it never
needs the workbook at run time. Re-run this when the workbook changes:

    python synthetic/tools/extract_spec.py path/to/V2_NBFCs_...MasterFile.xlsx
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import openpyxl

OUT = Path(__file__).resolve().parents[1] / "lekha_synth" / "spec"


def _rows(ws, header_text):
    rows = list(ws.iter_rows(values_only=True))
    for i, r in enumerate(rows):
        if r and any(c == header_text for c in r):
            hdr = [str(c).strip() if c is not None else "" for c in r]
            return hdr, rows[i + 1 :]
    raise ValueError(f"header {header_text!r} not found in {ws.title}")


def _clean(v):
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def _split(v):
    return [p.strip() for p in _clean(v).split(",") if p.strip()]


def main(path: str) -> None:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    OUT.mkdir(parents=True, exist_ok=True)

    hdr, rows = _rows(wb["A24"], "Report (standard name)")
    c = {h: i for i, h in enumerate(hdr)}
    reports = []
    for r in rows:
        name = _clean(r[c["Report (standard name)"]])
        if not name:
            continue
        reports.append(
            {
                "report": name,
                "purpose": _clean(r[c["Purpose"]]),
                "client_names": _split(r[c["Common Report Names (client variants)"]]),
            }
        )

    hdr, rows = _rows(wb["A25"], "Standard Column Name")
    c = {h: i for i, h in enumerate(hdr)}
    columns = []
    for r in rows:
        rep, col = _clean(r[c["Report"]]), _clean(r[c["Standard Column Name"]])
        if not rep or not col:
            continue
        columns.append(
            {
                "report": rep,
                "column": col,
                "type": _clean(r[c["Data Type"]]),
                "description": _clean(r[c["Description"]]),
                "aliases": _split(r[c["Common Aliases (client variants)"]]),
                "required": _clean(r[c["Required (Key / Y / N)"]]),
                "scope": _clean(r[c["Scope"]]),
                "refs": _split(r[c["Used In (Procedure Refs)"]]),
            }
        )

    procs = []
    for sheet in ("A20", "A21"):
        hdr, rows = _rows(wb[sheet], "Ref")
        c = {h: i for i, h in enumerate(hdr)}
        for r in rows:
            ref = _clean(r[c["Ref"]])
            if not re.match(r"^[A-Z]{2,3}-\d{2}$", ref):
                continue
            procs.append(
                {
                    "sheet": sheet,
                    "ref": ref,
                    "group": _clean(r[c["Header"]]),
                    "name": _clean(r[c["Sub Header"]]),
                    "columns": _split(r[c["Columns Used (standard names)"]]),
                    "data_source": _clean(r[c["Data Source"]]),
                    "priority": _clean(r[c.get("Priority", c["Ref"])]),
                }
            )

    for name, data in (
        ("a24_reports.json", reports),
        ("a25_columns.json", columns),
        ("procedures.json", procs),
    ):
        (OUT / name).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(reports)} reports, {len(columns)} columns, {len(procs)} procedures -> {OUT}")


if __name__ == "__main__":
    main(sys.argv[1])
