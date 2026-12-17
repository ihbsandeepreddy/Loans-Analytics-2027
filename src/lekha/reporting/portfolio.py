"""Queries behind the dashboards: data readiness and portfolio analytics.

Every function takes a DuckDB connection to the engagement catalog (with the check
helper views installed, see :func:`connect`) and returns a pandas DataFrame. They read
Silver only, so PII stays tokenised.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from lekha.checks import sql as sqlkit
from lekha.dictionary import load_dictionary
from lekha.storage import Engagement, Manifest, refresh_catalog
from lekha.types import sql_str

DPD_BUCKETS = ("Current", "1-30", "31-60", "61-90", "90+")
STAGES = ("STAGE1", "STAGE2", "STAGE3")


def connect(e: Engagement | str | Path, refresh: bool = True) -> duckdb.DuckDBPyConnection:
    """A read-only catalog connection with the helper views (``v_ead``, ``v_loan`` ...)."""
    e = e if isinstance(e, Engagement) else Engagement(Path(e).resolve())
    if refresh or not e.catalog_path.exists():
        refresh_catalog(e)
    from lekha import limits
    from lekha.storage.catalog import connect_file

    con = limits.apply(connect_file(e.catalog_path, read_only=True))
    sqlkit.install(con)
    return con


def _df(con: duckdb.DuckDBPyConnection, q: str) -> pd.DataFrame:
    return con.sql(q).df()


def readiness(e: Engagement | str | Path) -> pd.DataFrame:
    """One row per A24 report: received, tapes, rows, rejects, missing required columns."""
    e = e if isinstance(e, Engagement) else Engagement(Path(e).resolve())
    loads = Manifest.read(e).current_loads()
    rows = []
    for r in load_dictionary().reports:
        mine = [x for x in loads if x.report == r.slug]
        ok = [x for x in mine if x.status == "silver"]
        rows.append(
            {
                "report": r.name,
                "slug": r.slug,
                "received": bool(ok),
                "status": ("Loaded" if ok else ("Needs mapping" if mine else "Not received")),
                "tapes": len({x.as_on_date for x in ok}),
                "latest_tape": max((x.as_on_date for x in ok), default=None),
                "rows": sum(x.rows_silver for x in ok),
                "rejected": sum(x.rows_rejected for x in mine),
                "duplicate_keys": sum(x.duplicate_keys for x in ok),
                "missing_required": ", ".join(
                    sorted({c for x in mine for c in x.missing_required})
                ),
                "warnings": sum(len(x.warnings) for x in mine),
            }
        )
    return pd.DataFrame(rows)


def tapes(con: duckdb.DuckDBPyConnection) -> list:
    return [r[0] for r in con.execute("SELECT tape FROM v_tapes ORDER BY tape").fetchall()]


def aum_trend(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Principal outstanding and loan count by tape and product."""
    return _df(
        con,
        """SELECT tape, coalesce(product_code, '(blank)') AS product,
                  CAST(sum(outstanding_principal) AS DOUBLE) AS pos, count(*) AS loans
           FROM v_ead WHERE coalesce(outstanding_principal, 0) <> 0
           GROUP BY ALL ORDER BY tape, product""",
    )


def disbursement_trend(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Disbursed amount and count by month and product (Loan Master, months with EAD tapes)."""
    return _df(
        con,
        """SELECT CAST(date_trunc('month', disbursement_date) AS DATE) AS month,
                  coalesce(product_code, '(blank)') AS product,
                  CAST(sum(disbursed_amount) AS DOUBLE) AS amount, count(*) AS loans
           FROM v_loan
           WHERE disbursement_date >= (SELECT date_trunc('month', min(tape)) FROM v_tapes)
             AND disbursement_date <= (SELECT max(tape) FROM v_tapes)
           GROUP BY ALL ORDER BY month, product""",
    )


def dpd_mix(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Principal outstanding by tape and DPD bucket, with each bucket's share of the tape."""
    df = _df(
        con,
        """SELECT tape,
                  CASE WHEN coalesce(dpd, 0) <= 0 THEN 'Current'
                       WHEN dpd <= 30 THEN '1-30' WHEN dpd <= 60 THEN '31-60'
                       WHEN dpd <= 90 THEN '61-90' ELSE '90+' END AS bucket,
                  CAST(sum(outstanding_principal) AS DOUBLE) AS pos, count(*) AS loans
           FROM v_ead WHERE coalesce(outstanding_principal, 0) > 0
           GROUP BY ALL""",
    )
    if df.empty:
        return df
    df["share_pct"] = df.pos / df.groupby("tape").pos.transform("sum") * 100
    df["order"] = df.bucket.map({b: i for i, b in enumerate(DPD_BUCKETS)})
    return df.sort_values(["tape", "order"]).reset_index(drop=True)


def npa_trend(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Gross NPA % (by principal outstanding) by tape and product."""
    return _df(
        con,
        """SELECT tape, coalesce(product_code, '(blank)') AS product,
                  CAST(coalesce(sum(outstanding_principal) FILTER (WHERE npa_flag), 0) * 100.0
                       / nullif(sum(outstanding_principal), 0) AS DOUBLE) AS npa_pct
           FROM v_ead WHERE coalesce(outstanding_principal, 0) > 0
           GROUP BY ALL ORDER BY tape, product""",
    )


def stage_migration(con: duckdb.DuckDBPyConnection, start, end) -> pd.DataFrame:
    """Loans by stage at ``start`` (rows) and at ``end`` (columns), with principal at start.

    Loans gone by ``end`` are in the ``Closed / off book`` column.
    """
    return _df(
        con,
        f"""WITH a AS (SELECT lan, stage, outstanding_principal FROM v_ead
                       WHERE tape = {sql_str(str(start))}::DATE),
                 b AS (SELECT lan, stage FROM v_ead WHERE tape = {sql_str(str(end))}::DATE)
            SELECT coalesce(a.stage, '(blank)') AS from_stage,
                   coalesce(b.stage, 'Closed / off book') AS to_stage,
                   count(*) AS loans, CAST(sum(a.outstanding_principal) AS DOUBLE) AS pos
            FROM a LEFT JOIN b USING (lan) GROUP BY ALL ORDER BY 1, 2""",
    )


def loan_history(con: duckdb.DuckDBPyConnection, lan: str) -> pd.DataFrame:
    """Every EAD tape of one LAN."""
    return _df(
        con,
        f"""SELECT tape, CAST(outstanding_principal AS DOUBLE) AS outstanding_principal, dpd,
                   stage, npa_flag, CAST(provision_amount AS DOUBLE) AS provision_amount,
                   loan_status
            FROM v_ead WHERE lan = {sql_str(lan)} ORDER BY tape""",
    )


def loan_profile(con: duckdb.DuckDBPyConnection, lan: str) -> dict:
    """Loan Master terms of one LAN (no PII: Loan Master holds none)."""
    df = _df(
        con,
        f"""SELECT lan, customer_id, product_code, branch_code, dealer_code, sanction_date,
                   disbursement_date, CAST(disbursed_amount AS DOUBLE) AS disbursed_amount,
                   roi_pct, tenure_months, CAST(emi_amount AS DOUBLE) AS emi_amount,
                   maturity_date, loan_status
            FROM v_loan WHERE lan = {sql_str(lan)}""",
    )
    return df.iloc[0].to_dict() if len(df) else {}


def loan_dimensions(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """LAN to product, branch and dealer, to slice exceptions."""
    return _df(con, "SELECT lan, product_code, branch_code, dealer_code FROM v_loan")


def exceptions_frame(con: duckdb.DuckDBPyConnection, exceptions) -> pd.DataFrame:
    """A run's exceptions (Arrow, dispositions applied) with the LAN and its product, branch
    and dealer, for slicing. The LAN is the entity for loan-level checks, else ``details.lan``.
    """
    con.register("_x", exceptions)
    try:
        return con.sql(
            """SELECT x.*, l.product_code AS product, l.branch_code AS branch,
                      l.dealer_code AS dealer
               FROM (SELECT *, CASE WHEN entity_type = 'lan' THEN entity_id
                                    ELSE json_extract_string(details, '$.lan') END AS lan
                     FROM _x) x
               LEFT JOIN v_loan l USING (lan)"""
        ).df()
    finally:
        con.unregister("_x")
