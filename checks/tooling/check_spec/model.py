"""Pydantic model of one check spec (checks/a20/*.yaml, checks/a21/*.yaml).

Extends the example spec in the blueprint ("Check engine > Check spec") with
traceability fields (source_row, procedure, data_source_raw), structured
params, typed report periods, and a ``judgment`` block that says whether the
check needs auditor judgment to conclude.
"""
from __future__ import annotations

import re
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

REF_RE = re.compile(r"^[A-Z]{2,3}-\d{2}$")
SNAKE_RE = re.compile(r"^[a-z][a-z0-9_]*$")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceSheet(str, Enum):
    A20 = "A20"
    A21 = "A21"


class Priority(str, Enum):
    core = "Core"
    optional = "Optional"


class Frequency(str, Enum):
    each_data_cut = "Each data cut"
    monthly = "Monthly"
    quarterly = "Quarterly"
    quarterly_new = "Quarterly - new loans"
    year_end = "Year-end"
    annual = "Annual"


class Assertion(str, Enum):
    OCC = "OCC"  # Occurrence
    COM = "COM"  # Completeness
    ACC = "ACC"  # Accuracy
    COF = "COF"  # Cut-off
    CLS = "CLS"  # Classification
    EXS = "EXS"  # Existence
    RO = "R&O"   # Rights & Obligations
    VAL = "VAL"  # Valuation & Allocation


class Period(str, Enum):
    current = "current"
    previous = "previous"
    history = "history"


class Entity(str, Enum):
    lan = "lan"
    customer = "customer"
    customer_group = "customer_group"
    asset = "asset"
    receipt = "receipt"
    transaction = "transaction"
    report = "report"
    user = "user"
    agent = "agent"
    dealer = "dealer"
    branch = "branch"
    product = "product"
    segment = "segment"
    cohort = "cohort"
    cluster = "cluster"
    pool = "pool"
    gl_account = "gl_account"
    counterparty = "counterparty"
    scenario = "scenario"
    return_line = "return_line"
    portfolio = "portfolio"


class ImplKind(str, Enum):
    sql = "sql"
    python = "python"


class ImplStatus(str, Enum):
    planned = "planned"
    implemented = "implemented"


class Automation(str, Enum):
    full = "full"
    parameterised = "parameterised"
    assisted = "assisted"
    manual_heavy = "manual_heavy"


class JudgmentReason(str, Enum):
    policy_threshold = "policy_threshold"
    materiality = "materiality"
    external_evidence = "external_evidence"
    documentary_approval = "documentary_approval"
    accounting_judgment = "accounting_judgment"
    model_assumptions = "model_assumptions"
    investigative_review = "investigative_review"
    regulatory_interpretation = "regulatory_interpretation"


class ParamSource(str, Enum):
    workbook = "workbook"        # value stated in A20/A21
    regulation = "regulation"    # statutory / RBI value; confirm it is current
    policy = "policy"            # client policy, entered per engagement
    materiality = "materiality"  # from A11 materiality
    auditor = "auditor"          # auditor's choice, documented
    dictionary = "dictionary"    # derived from the A25 dictionary


class SpecStatus(str, Enum):
    draft = "draft"      # transcribed from the workbook, not yet reviewed
    reviewed = "reviewed"  # an auditor has read the spec
    ready = "ready"      # params, severity and impl complete


class ReportRef(Strict):
    name: str
    periods: list[Period] = Field(default_factory=lambda: [Period.current])


class Param(Strict):
    default: Any = None
    unit: Optional[str] = None
    source: ParamSource
    note: Optional[str] = None


class Severity(Strict):
    high: Optional[str] = None
    medium: Optional[str] = None
    low: Optional[str] = None


class Impl(Strict):
    kind: ImplKind
    file: str
    status: ImplStatus = ImplStatus.planned

    @model_validator(mode="after")
    def _ext_matches_kind(self) -> "Impl":
        want = ".sql" if self.kind is ImplKind.sql else ".py"
        if not self.file.endswith(want):
            raise ValueError(f"impl.file must end with {want} for kind {self.kind.value}")
        return self


class Judgment(Strict):
    required: bool
    automation: Automation
    reasons: list[JudgmentReason] = Field(default_factory=list)
    note: Optional[str] = None

    @model_validator(mode="after")
    def _consistent(self) -> "Judgment":
        needs = self.automation in (Automation.assisted, Automation.manual_heavy)
        if self.required != needs:
            raise ValueError(
                f"judgment.required must be {needs} when automation is {self.automation.value}"
            )
        if self.required and not (self.note and self.reasons):
            raise ValueError("a check that needs judgment must give reasons and a note")
        if self.automation is Automation.parameterised and not self.reasons:
            raise ValueError("a parameterised check must say what the parameters depend on (reasons)")
        return self


class CheckSpec(Strict):
    ref: str
    source_sheet: SourceSheet
    source_row: int = Field(gt=0)
    group: str
    group_code: str
    title: str
    procedure: str
    priority: Priority
    frequency: Frequency
    assertions: list[Assertion] = Field(min_length=1)
    reports: list[ReportRef] = Field(min_length=1)
    data_source_raw: str
    columns: list[str] = Field(default_factory=list)
    supporting_columns: list[str] = Field(default_factory=list)
    derived_columns: list[str] = Field(default_factory=list)
    new_columns: list[str] = Field(default_factory=list)
    column_selectors: list[str] = Field(default_factory=list)
    builds_on: list[str] = Field(default_factory=list)
    related: list[str] = Field(default_factory=list)
    params: dict[str, Param] = Field(default_factory=dict)
    severity: Severity = Field(default_factory=Severity)
    impl: Impl
    entity: Entity
    amount_at_risk: Optional[str] = None
    judgment: Judgment
    spec_status: SpecStatus = SpecStatus.draft

    @field_validator("ref")
    @classmethod
    def _ref(cls, v: str) -> str:
        if not REF_RE.match(v):
            raise ValueError(f"ref {v!r} must look like AC-05 or DCI-00")
        return v

    @field_validator("builds_on", "related")
    @classmethod
    def _refs(cls, v: list[str]) -> list[str]:
        for r in v:
            if r != "ALL" and not REF_RE.match(r):
                raise ValueError(f"{r!r} is not a check ref")
        return v

    @field_validator("columns", "supporting_columns", "derived_columns", "new_columns")
    @classmethod
    def _snake(cls, v: list[str]) -> list[str]:
        for c in v:
            if not SNAKE_RE.match(c):
                raise ValueError(f"column {c!r} is not a snake_case standard name")
        if len(set(v)) != len(v):
            raise ValueError("duplicate column names")
        return v

    @field_validator("params")
    @classmethod
    def _param_names(cls, v: dict[str, Param]) -> dict[str, Param]:
        for k in v:
            if not SNAKE_RE.match(k):
                raise ValueError(f"param {k!r} must be snake_case")
        return v

    @model_validator(mode="after")
    def _cross_field(self) -> "CheckSpec":
        if self.ref.split("-")[0] != self.group_code:
            raise ValueError("group_code must equal the ref prefix")
        if set(self.columns) & set(self.supporting_columns):
            raise ValueError("a column cannot be both in columns and supporting_columns")
        if self.ref in self.builds_on or self.ref in self.related:
            raise ValueError("a check cannot build on or relate to itself")
        if self.amount_at_risk and self.amount_at_risk not in (
            self.columns + self.supporting_columns + self.derived_columns + self.new_columns
        ):
            raise ValueError("amount_at_risk must be one of the check's columns")
        if self.spec_status is SpecStatus.ready:
            if not any([self.severity.high, self.severity.medium, self.severity.low]):
                raise ValueError("a ready spec needs at least one severity rule")
            if any(p.default is None for p in self.params.values()):
                raise ValueError("a ready spec needs a value for every param")
            if self.impl.status is not ImplStatus.implemented:
                raise ValueError("a ready spec needs an implemented impl")
        return self
