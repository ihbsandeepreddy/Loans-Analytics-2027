"""SQL toolkit for check implementations.

**Output contract.** A check query returns one row per exception. Only ``entity_id`` is
required; these columns are recognised by name and everything else goes into ``details``
(JSON):

======================  ===========================================================
``entity_id``           the LAN, receipt, customer, report, ``product|date`` ...
``entity_type``         defaults to the spec's ``entity``
``severity``            High / Medium / Low; else the severity rules, else Medium
``amount_at_risk``      defaults to the spec's ``amount_at_risk`` column if returned
``expected``/``actual`` any type, stored as text
``difference``          numeric
``as_on_date``          tape the exception relates to
``source_report``       report slug; defaults to the first required report
``source_load_id``      ``_load_id`` of the row, for drill-down
``source_row_no``       ``_row_no`` of the row
``reason``              short text of why the row is an exception (kept in details)
======================  ===========================================================

**Header directives** (comment lines anywhere in the file)::

    -- requires: loan_master, ead          report slugs that must be received
    -- population: SELECT count(*) FROM v_loan
    -- param tolerance_abs = 1             implementation default when the spec has none
    -- severity high = amount_at_risk >= 1000000

**Placeholders.** ``{{name}}`` is replaced by a SQL literal of a parameter or a context
value: ``period_start``, ``period_end``, ``as_on_date`` (latest tape), ``prev_tape``.

**Helper views and macros** created for every run (see :func:`install`):

* ``v_loan``      Loan Master, one row per LAN (first occurrence)
* ``v_customer``  Customer Master, one row per customer
* ``v_tapes``     every EAD tape date with its previous tape (``tape``, ``prev_tape``)
* ``v_ead``, ``v_npa``, ``v_int``   EAD, NPA Report, Interest File with ``tape``
  (= ``as_on_date`` of the row, falling back to ``_tape_date``)
* ``pmt(roi_pct, n, principal)``  EMI on a reducing balance (monthly rate = ROI/1200)
* ``days(a, b)``  ``b - a`` in days
* ``mdiff(a, b)`` whole calendar months from ``a`` to ``b``
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import duckdb

from lekha.types import sql_str

_PLACEHOLDER = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def literal(v: Any) -> str:
    """A Python value as a DuckDB SQL literal."""
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, int | float | Decimal):
        return repr(v) if not isinstance(v, Decimal) else str(v)
    if isinstance(v, datetime):
        return f"TIMESTAMP {sql_str(v.isoformat(sep=' '))}"
    if isinstance(v, date):
        return f"DATE {sql_str(v.isoformat())}"
    if isinstance(v, list | tuple):
        return "[" + ", ".join(literal(x) for x in v) + "]"
    if isinstance(v, dict):
        items = ", ".join(f"{sql_str(str(k))}: {literal(x)}" for k, x in v.items())
        return "MAP {" + items + "}"
    return sql_str(str(v))


def render(sql: str, values: dict[str, Any]) -> str:
    """Replace ``{{name}}`` placeholders; an unknown name is an error."""

    def sub(m: re.Match) -> str:
        name = m.group(1)
        if name not in values:
            raise KeyError(f"unknown placeholder {{{{{name}}}}}")
        return literal(values[name])

    return _PLACEHOLDER.sub(sub, sql)


_VIEWS = """
CREATE OR REPLACE TEMP VIEW v_loan AS
  SELECT * EXCLUDE (_rn) FROM (
    SELECT *, row_number() OVER (PARTITION BY lan ORDER BY _tape_date DESC, _row_no) AS _rn
    FROM silver_loan_master WHERE lan IS NOT NULL) WHERE _rn = 1;
CREATE OR REPLACE TEMP VIEW v_customer AS
  SELECT * EXCLUDE (_rn) FROM (
    SELECT *, row_number() OVER (PARTITION BY customer_id ORDER BY _tape_date DESC, _row_no)
      AS _rn FROM silver_customer_master WHERE customer_id IS NOT NULL) WHERE _rn = 1;
CREATE OR REPLACE TEMP VIEW v_ead AS
  SELECT *, coalesce(as_on_date, _tape_date) AS tape FROM silver_ead;
CREATE OR REPLACE TEMP VIEW v_npa AS
  SELECT *, coalesce(as_on_date, _tape_date) AS tape FROM silver_npa_report;
CREATE OR REPLACE TEMP VIEW v_int AS
  SELECT *, coalesce(as_on_date, _tape_date) AS tape FROM silver_interest_file;
CREATE OR REPLACE TEMP VIEW v_tapes AS
  SELECT tape, lag(tape) OVER (ORDER BY tape) AS prev_tape
  FROM (SELECT DISTINCT tape FROM v_ead);
CREATE OR REPLACE TEMP MACRO pmt(roi, n, pv) AS
  CASE WHEN n IS NULL OR n <= 0 THEN NULL
       WHEN roi = 0 THEN pv / n
       ELSE pv * (roi / 1200.0) / (1 - power(1 + roi / 1200.0, -n)) END;
CREATE OR REPLACE TEMP MACRO days(a, b) AS date_diff('day', a, b);
CREATE OR REPLACE TEMP MACRO mdiff(a, b) AS
  (year(b) - year(a)) * 12 + month(b) - month(a);
"""


def install(con: duckdb.DuckDBPyConnection) -> None:
    """Create the helper views and macros on a catalog connection."""
    for stmt in _VIEWS.split(";"):
        if stmt.strip():
            con.execute(stmt).fetchall()
