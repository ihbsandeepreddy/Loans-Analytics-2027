"""Validate the check catalog.

    python -m check_spec.validate                 # validate checks/a20 and checks/a21
    python -m check_spec.validate --expect A20=142 --expect A21=66
    python -m check_spec.validate --write-schema  # refresh schema/check_spec.schema.json

Per file: the Pydantic schema in model.py. Across the catalog: unique refs,
file names, A25 column names, A24 report names, builds_on / related refs
that exist, no builds_on cycles, amount_at_risk typed Amount, and impl files
present once marked implemented.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import ValidationError

from .model import CheckSpec, ImplStatus

CHECKS_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = CHECKS_DIR.parent
SCHEMA_PATH = CHECKS_DIR / "schema" / "check_spec.schema.json"
A25_TYPES = {"Amount", "Text", "Date", "Code", "Rate", "Integer", "Flag"}


@dataclass
class Result:
    specs: dict[str, CheckSpec] = field(default_factory=dict)
    paths: dict[str, Path] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def load_reference(checks_dir: Path = CHECKS_DIR) -> tuple[dict, dict]:
    ref = checks_dir / "reference"
    columns = yaml.safe_load((ref / "a25_columns.yaml").read_text())
    reports = yaml.safe_load((ref / "a24_reports.yaml").read_text())
    return columns, reports


def _slug_name(ref: str, title: str) -> str:
    from .generate import spec_filename

    return spec_filename(ref, title)


def validate_catalog(checks_dir: Path = CHECKS_DIR, expect: dict[str, int] | None = None) -> Result:
    res = Result()
    columns, reports = load_reference(checks_dir)

    for sheet in ("a20", "a21"):
        for path in sorted((checks_dir / sheet).glob("*.yaml")):
            rel = path.relative_to(checks_dir)
            try:
                data = yaml.safe_load(path.read_text())
                spec = CheckSpec.model_validate(data)
            except (yaml.YAMLError, ValidationError) as e:
                res.errors.append(f"{rel}: {e}")
                continue
            if spec.ref in res.specs:
                res.errors.append(f"{rel}: duplicate ref {spec.ref} (also {res.paths[spec.ref]})")
                continue
            res.specs[spec.ref] = spec
            res.paths[spec.ref] = rel
            if spec.source_sheet.value.lower() != sheet:
                res.errors.append(f"{rel}: source_sheet {spec.source_sheet.value} but file is in {sheet}/")
            want = _slug_name(spec.ref, spec.title)
            if path.stem != want:
                res.errors.append(f"{rel}: file name should be {want}.yaml")
            want_impl = f"checks/{sheet}/{want}.{'sql' if spec.impl.kind.value == 'sql' else 'py'}"
            if spec.impl.file != want_impl:
                res.warnings.append(f"{rel}: impl.file {spec.impl.file} differs from convention {want_impl}")
            if spec.impl.status is ImplStatus.implemented and not (REPO_ROOT / spec.impl.file).exists():
                res.errors.append(f"{rel}: impl marked implemented but {spec.impl.file} is missing")

            for c in spec.columns + spec.supporting_columns:
                if c not in columns:
                    res.errors.append(f"{rel}: column {c!r} is not an A25 standard name")
            for c in spec.derived_columns + spec.new_columns:
                if c in columns:
                    res.errors.append(f"{rel}: {c!r} is now in A25; move it to columns")
            for s in spec.column_selectors:
                kind, _, val = s.partition(":")
                if kind != "type" or val not in A25_TYPES:
                    res.errors.append(f"{rel}: column selector {s!r} must be type:<A25 type>")
            for r in spec.reports:
                if r.name == "ALL":
                    continue
                if r.name not in reports:
                    res.errors.append(f"{rel}: report {r.name!r} is not in reference/a24_reports.yaml")
                elif not reports[r.name].get("in_a24", True):
                    res.warnings.append(f"{rel}: source {r.name!r} is not an A24 report")
            if spec.amount_at_risk in columns and columns[spec.amount_at_risk]["type"] != "Amount":
                res.errors.append(f"{rel}: amount_at_risk {spec.amount_at_risk!r} is not an Amount column")
            if spec.source_sheet.value == "A20" and spec.builds_on:
                res.errors.append(f"{rel}: A20 checks do not build on other checks")
            if spec.source_sheet.value == "A21" and not spec.builds_on:
                res.errors.append(f"{rel}: A21 checks must name the check they build on")

    for ref, spec in res.specs.items():
        for b in spec.builds_on + spec.related:
            if b != "ALL" and b not in res.specs:
                res.errors.append(f"{res.paths[ref]}: refers to unknown check {b}")

    # builds_on must be acyclic so the runner can order checks
    state: dict[str, int] = {}

    def visit(ref: str, stack: list[str]) -> None:
        if state.get(ref) == 2:
            return
        if state.get(ref) == 1:
            res.errors.append(f"builds_on cycle: {' -> '.join(stack + [ref])}")
            return
        state[ref] = 1
        spec = res.specs.get(ref)
        deps = [] if spec is None else spec.builds_on
        if deps == ["ALL"]:
            deps = [r for r in res.specs if r != ref and res.specs[r].builds_on != ["ALL"]]
        for d in deps:
            if d in res.specs:
                visit(d, stack + [ref])
        state[ref] = 2

    for ref in res.specs:
        visit(ref, [])

    if expect:
        for sheet, n in expect.items():
            got = sum(1 for s in res.specs.values() if s.source_sheet.value == sheet)
            if got != n:
                res.errors.append(f"expected {n} {sheet} checks, found {got}")
    return res


def schema_json() -> str:
    return json.dumps(CheckSpec.model_json_schema(), indent=2) + "\n"


def summary(res: Result) -> str:
    from collections import Counter

    autos = Counter(s.judgment.automation.value for s in res.specs.values())
    judg = sum(s.judgment.required for s in res.specs.values())
    sheets = Counter(s.source_sheet.value for s in res.specs.values())
    kinds = Counter(s.impl.kind.value for s in res.specs.values())
    return (
        f"{len(res.specs)} specs ({', '.join(f'{k} {v}' for k, v in sorted(sheets.items()))}); "
        f"needs judgment {judg}; automation {dict(sorted(autos.items()))}; impl {dict(sorted(kinds.items()))}"
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--expect", action="append", default=[], help="SHEET=N expected count, e.g. A20=142")
    ap.add_argument("--write-schema", action="store_true", help="write the JSON Schema and exit")
    ap.add_argument("--quiet-warnings", action="store_true")
    args = ap.parse_args(argv)

    if args.write_schema:
        SCHEMA_PATH.parent.mkdir(exist_ok=True)
        SCHEMA_PATH.write_text(schema_json())
        print(f"wrote {SCHEMA_PATH.relative_to(REPO_ROOT)}")
        return 0

    expect = dict((k, int(v)) for k, v in (e.split("=") for e in args.expect))
    res = validate_catalog(expect=expect)
    if not args.quiet_warnings:
        for w in res.warnings:
            print(f"warning: {w}")
    for e in res.errors:
        print(f"error: {e}")
    print(summary(res))
    print("OK" if res.ok else f"FAILED with {len(res.errors)} error(s)")
    return 0 if res.ok else 1


if __name__ == "__main__":
    sys.exit(main())
