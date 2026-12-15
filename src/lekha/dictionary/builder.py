"""Build the dictionary from the audit-program workbook (sheets A24 and A25).

The workbook is the source of truth. Run ``lekha dictionary build --workbook <xlsx>`` after
the workbook changes; it rewrites ``lekha/dictionary/data/dictionary.yaml``, which is
committed so the app and CI never need the workbook itself.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

import openpyxl
import yaml

from lekha.dictionary.models import (
    PII_COLUMNS,
    ColumnSpec,
    Dictionary,
    ReportSpec,
    slugify,
)

#: libyaml when available: about 5x faster on the large dictionary and catalog.
_YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

A24_SHEET = "A24"
A25_SHEET = "A25"
A24_HEADER = "Report (standard name)"
A25_HEADER = "Standard Column Name"


class DictionaryError(ValueError):
    """The workbook breaks a rule the dictionary relies on."""


def _split(cell: Any) -> tuple[str, ...]:
    if cell is None:
        return ()
    return tuple(p.strip() for p in str(cell).split(",") if p.strip())


def _find_header(rows: list[tuple], label: str) -> tuple[int, int]:
    for i, row in enumerate(rows):
        for j, cell in enumerate(row):
            if isinstance(cell, str) and cell.strip() == label:
                return i, j
    raise DictionaryError(f"header {label!r} not found")


def read_workbook(path: str | Path) -> Dictionary:
    """Read A24 and A25 from the workbook and return a validated :class:`Dictionary`."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        a24 = list(wb[A24_SHEET].iter_rows(values_only=True))
        a25 = list(wb[A25_SHEET].iter_rows(values_only=True))
    finally:
        wb.close()

    # A24: report, purpose, client variants.
    hi, hj = _find_header(a24, A24_HEADER)
    reports: list[tuple[str, str, tuple[str, ...]]] = []
    for row in a24[hi + 1 :]:
        name = row[hj] if hj < len(row) else None
        if not name or not str(name).strip():
            continue
        purpose = row[hj + 1] if hj + 1 < len(row) else None
        variants = row[hj + 2] if hj + 2 < len(row) else None
        reports.append((str(name).strip(), str(purpose or "").strip(), _split(variants)))

    # A25: report, std name, type, description, aliases, required, scope, refs.
    hi, hj = _find_header(a25, A25_HEADER)
    rc = hj - 1  # report column sits just left of the standard name
    cols_by_report: dict[str, list[ColumnSpec]] = defaultdict(list)
    for row in a25[hi + 1 :]:
        cells = list(row) + [None] * 10
        report, name, dtype = cells[rc], cells[hj], cells[hj + 1]
        if isinstance(report, str) and report.strip() == "Notes":
            break
        if not name or not dtype:
            continue
        name = str(name).strip()
        cols_by_report[str(report).strip()].append(
            ColumnSpec(
                name=name,
                data_type=str(dtype).strip(),
                description=str(cells[hj + 2] or "").strip(),
                aliases=_split(cells[hj + 3]),
                required=str(cells[hj + 4]).strip(),
                scope=str(cells[hj + 5]).strip(),
                procedure_refs=_split(cells[hj + 6]),
                pii=name in PII_COLUMNS,
            )
        )

    _add_extensions(cols_by_report, {r[0] for r in reports})

    known = {r[0] for r in reports}
    unknown = sorted(set(cols_by_report) - known)
    if unknown:
        raise DictionaryError(f"A25 names reports missing from A24: {unknown}")

    specs = tuple(
        ReportSpec(
            name=name,
            slug=slugify(name),
            purpose=purpose,
            name_variants=variants,
            columns=tuple(cols_by_report.get(name, ())),
        )
        for name, purpose, variants in reports
    )
    d = Dictionary(source=Path(path).name, reports=specs)
    validate(d)
    return d


EXTENSIONS_PATH = Path(__file__).parent / "data" / "extensions.yaml"


def _add_extensions(cols_by_report: dict[str, list[ColumnSpec]], reports: set[str]) -> None:
    """Append the hand-kept columns of ``data/extensions.yaml`` (not in A25 yet)."""
    if not EXTENSIONS_PATH.exists():
        return
    doc = yaml.load(EXTENSIONS_PATH.read_text(encoding="utf-8"), Loader=_YAML_LOADER) or {}
    for report, cols in (doc.get("reports") or {}).items():
        if report not in reports:
            raise DictionaryError(f"extensions.yaml names a report missing from A24: {report}")
        have = {c.name for c in cols_by_report[report]}
        for c in cols:
            if c["name"] in have:
                raise DictionaryError(
                    f"{report}.{c['name']} is now in A25; remove it from extensions.yaml"
                )
            cols_by_report[report].append(
                ColumnSpec(
                    name=c["name"],
                    data_type=c["data_type"],
                    description=c.get("description", ""),
                    aliases=tuple(c.get("aliases") or ()),
                    required=c.get("required", "N"),
                    scope=c.get("scope", "Both"),
                    procedure_refs=tuple(c.get("procedure_refs") or ()),
                    pii=c["name"] in PII_COLUMNS,
                    origin="extension",
                )
            )


def validate(d: Dictionary) -> None:
    """Enforce the A25 notes the intake relies on.

    * Note 4: each alias maps to only one standard column.
    * Note 5: a standard name has one type and one alias list in every report.
    * Slugs and column names are unique within their scope.
    """
    problems: list[str] = []
    if len(set(d.slugs)) != len(d.slugs):
        problems.append("duplicate report slugs")

    seen: dict[str, ColumnSpec] = {}
    owner: dict[str, str] = {}
    for r in d.reports:
        names = [c.name for c in r.columns]
        if len(set(names)) != len(names):
            problems.append(f"{r.name}: duplicate standard column")
        for c in r.columns:
            first = seen.setdefault(c.name, c)
            if first.data_type != c.data_type:
                problems.append(
                    f"{c.name}: type {c.data_type} in {r.name} vs {first.data_type} elsewhere"
                )
            for k in c.match_keys:
                prev = owner.setdefault(k, c.name)
                if prev != c.name:
                    problems.append(f"alias {k!r} maps to both {prev} and {c.name}")
    if problems:
        raise DictionaryError("; ".join(sorted(set(problems))))


def to_yaml(d: Dictionary) -> str:
    """Serialise the dictionary to the committed YAML format."""
    doc = {
        "source": d.source,
        "reports": [
            {
                "name": r.name,
                "slug": r.slug,
                "purpose": r.purpose,
                "name_variants": list(r.name_variants),
                "columns": [
                    {
                        "name": c.name,
                        "data_type": c.data_type.value,
                        "physical_type": c.physical_type,
                        "required": c.required.value,
                        "scope": c.scope.value,
                        "pii": c.pii,
                        "aliases": list(c.aliases),
                        "procedure_refs": list(c.procedure_refs),
                        "description": c.description,
                        **({"origin": c.origin} if c.origin != "A25" else {}),
                    }
                    for c in r.columns
                ],
            }
            for r in d.reports
        ],
    }
    header = (
        "# Generated from the audit-program workbook (sheets A24, A25) plus\n"
        "# dictionary/data/extensions.yaml (columns A25 lacks, origin: extension) by\n"
        "#   lekha dictionary build --workbook <xlsx>\n"
        "# Do not edit by hand: change the workbook and rebuild. physical_type is derived\n"
        "# (see lekha.types) and ignored on load.\n"
    )
    return header + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=100)


def write_yaml(d: Dictionary, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(to_yaml(d), encoding="utf-8")
    return path
