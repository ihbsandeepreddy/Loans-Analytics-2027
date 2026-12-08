"""Typed models for the A24 report list and the A25 column dictionary."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from functools import cached_property
from typing import Any

import pyarrow as pa
from pydantic import BaseModel, ConfigDict, Field, create_model

from lekha.types import DataType, physical_type


class Required(StrEnum):
    """A25 "Required" column. KEY = part of the report's unique key."""

    KEY = "Key"
    YES = "Y"
    NO = "N"


class Scope(StrEnum):
    """A25 "Scope": which procedure sheet uses the column."""

    BASIC = "Basic"
    ADVANCED = "Advanced"
    BOTH = "Both"


#: Standard columns the app treats as personal data and tokenises in Silver. This tag is
#: added by the app (it is not in A25), per the blueprint's security section.
PII_COLUMNS: frozenset[str] = frozenset(
    {
        "pan",
        "mobile_no",
        "customer_name",
        "address",
        "email",
        "birth_date",
        "bank_account_no",
        "father_name",
        "device_id",
    }
)


def normalise_header(text: str) -> str:
    """Normalise a header or alias for matching: lower case, alphanumerics, single spaces.

    ``"Loan Account No."``, ``"LOAN_ACCOUNT_NO"`` and ``" loan  account no "`` all become
    ``"loan account no"``. ``%`` becomes the word ``pct`` so ``"ECL %"`` stays distinct
    from ``"ECL"``.
    """
    text = str(text).lower().replace("%", " pct ")
    return " ".join(re.sub(r"[^0-9a-z]+", " ", text).split())


def slugify(name: str) -> str:
    """Turn a report name into a table-safe slug: ``"GL/TB"`` -> ``"gl_tb"``."""
    return "_".join(re.sub(r"[^0-9a-z]+", " ", name.lower()).split())


class ColumnSpec(BaseModel):
    """One A25 row: a standard column as it appears in one report."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(description="Standard column name, snake_case.")
    data_type: DataType
    description: str = ""
    aliases: tuple[str, ...] = Field(default=(), description="Client header variants.")
    required: Required
    scope: Scope
    procedure_refs: tuple[str, ...] = ()
    pii: bool = False
    origin: str = Field("A25", description="A25, or extension (dictionary/data/extensions.yaml).")

    @property
    def physical_type(self) -> str:
        """DuckDB type in Silver. PII columns are stored as VARCHAR tokens."""
        if self.pii:
            return "VARCHAR"
        return physical_type(self.data_type, self.name)

    @property
    def match_keys(self) -> tuple[str, ...]:
        """Normalised strings that map a client header to this column."""
        keys = [normalise_header(self.name)] + [normalise_header(a) for a in self.aliases]
        return tuple(dict.fromkeys(k for k in keys if k))


class ReportSpec(BaseModel):
    """One A24 report with its A25 columns."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(description="Standard report name from A24.")
    slug: str = Field(description="Table-safe name used for Parquet folders and views.")
    purpose: str = ""
    name_variants: tuple[str, ...] = Field(default=(), description="Client report names.")
    columns: tuple[ColumnSpec, ...] = ()

    @property
    def key_columns(self) -> tuple[str, ...]:
        return tuple(c.name for c in self.columns if c.required is Required.KEY)

    @property
    def required_columns(self) -> tuple[str, ...]:
        """Key and Y columns: what core procedures need."""
        return tuple(c.name for c in self.columns if c.required is not Required.NO)

    def column(self, name: str) -> ColumnSpec:
        for c in self.columns:
            if c.name == name:
                return c
        raise KeyError(f"{self.name} has no column {name!r}")

    def has_column(self, name: str) -> bool:
        return any(c.name == name for c in self.columns)

    def arrow_schema(self) -> pa.Schema:
        """Arrow schema of this report's Silver table (standard columns only, no lineage)."""
        return pa.schema([pa.field(c.name, _arrow_type(c.physical_type)) for c in self.columns])

    def pydantic_model(self) -> type[BaseModel]:
        """A Pydantic model of one Silver row, generated from A25. All fields are optional
        except Key columns, mirroring A25's rule that blank keys are rejected."""
        fields: dict[str, Any] = {}
        for c in self.columns:
            py = _python_type(c.physical_type)
            if c.required is Required.KEY:
                fields[c.name] = (py, Field(description=c.description))
            else:
                fields[c.name] = (py | None, Field(default=None, description=c.description))
        model_name = "".join(p.capitalize() for p in self.slug.split("_")) + "Row"
        return create_model(model_name, **fields)


class Dictionary(BaseModel):
    """The machine-readable A24 + A25 dictionary."""

    model_config = ConfigDict(frozen=True)

    source: str = Field(default="", description="Workbook the dictionary was built from.")
    reports: tuple[ReportSpec, ...]

    @cached_property
    def _by_slug(self) -> dict[str, ReportSpec]:
        return {r.slug: r for r in self.reports}

    @cached_property
    def _by_name(self) -> dict[str, ReportSpec]:
        return {r.name: r for r in self.reports}

    def report(self, name_or_slug: str) -> ReportSpec:
        """Look up a report by its standard name or slug."""
        if name_or_slug in self._by_slug:
            return self._by_slug[name_or_slug]
        if name_or_slug in self._by_name:
            return self._by_name[name_or_slug]
        slug = slugify(name_or_slug)
        if slug in self._by_slug:
            return self._by_slug[slug]
        raise KeyError(f"unknown report {name_or_slug!r}")

    @property
    def slugs(self) -> tuple[str, ...]:
        return tuple(r.slug for r in self.reports)

    @cached_property
    def standard_columns(self) -> dict[str, ColumnSpec]:
        """Each unique standard column (first occurrence), across all reports."""
        out: dict[str, ColumnSpec] = {}
        for r in self.reports:
            for c in r.columns:
                out.setdefault(c.name, c)
        return out

    @cached_property
    def alias_index(self) -> dict[str, str]:
        """Normalised alias or standard name -> standard column name, across all reports."""
        out: dict[str, str] = {}
        for c in self.standard_columns.values():
            for k in c.match_keys:
                out.setdefault(k, c.name)
        return out


_ARROW = {
    "VARCHAR": pa.string(),
    "DATE": pa.date32(),
    "TIMESTAMP": pa.timestamp("us"),
    "BOOLEAN": pa.bool_(),
    "INTEGER": pa.int32(),
    "BIGINT": pa.int64(),
    "DECIMAL(18,2)": pa.decimal128(18, 2),
    "DECIMAL(9,4)": pa.decimal128(9, 4),
}

_PY = {
    "VARCHAR": str,
    "DATE": date,
    "TIMESTAMP": datetime,
    "BOOLEAN": bool,
    "INTEGER": int,
    "BIGINT": int,
    "DECIMAL(18,2)": Decimal,
    "DECIMAL(9,4)": Decimal,
}


def _arrow_type(physical: str) -> pa.DataType:
    return _ARROW[physical]


def _python_type(physical: str) -> type:
    return _PY[physical]
