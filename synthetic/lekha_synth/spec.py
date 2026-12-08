"""Access to the A20/A21/A24/A25 extracts in ``spec/``."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

_DIR = Path(__file__).parent / "spec"


@lru_cache
def reports() -> list[dict]:
    return json.loads((_DIR / "a24_reports.json").read_text())


@lru_cache
def columns() -> list[dict]:
    """A25 columns plus the extensions (a copy of lekha's dictionary/data/extensions.yaml)."""
    return json.loads((_DIR / "a25_columns.json").read_text()) + extensions()


@lru_cache
def extensions() -> list[dict]:
    """Columns A25 lacks (a copy of lekha's dictionary/data/extensions.yaml)."""
    return json.loads((_DIR / "a25_extensions.json").read_text())


@lru_cache
def procedures() -> list[dict]:
    return json.loads((_DIR / "procedures.json").read_text())


def report_names() -> list[str]:
    return [r["report"] for r in reports()]


def report_columns(report: str) -> list[dict]:
    return [c for c in columns() if c["report"] == report]


def column_types() -> dict[tuple[str, str], str]:
    return {(c["report"], c["column"]): c["type"] for c in columns()}
