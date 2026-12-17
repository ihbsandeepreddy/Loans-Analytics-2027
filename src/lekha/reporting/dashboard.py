"""Data for the Portfolio analytics dashboard: management MIS and audit-risk charts.

Every function takes a read-only catalog connection (:func:`lekha.reporting.portfolio.connect`)
and returns plain rows. A chart whose report is not loaded returns ``[]`` and the screen
leaves it out. :func:`dashboard` gathers them all.

Management (MIS): POS and loans by tape and product, disbursements and collections by month,
collection efficiency against the schedule, yield and weighted ROI, stage mix by tape, ticket
size, ROI and tenure distributions, vintage delinquency, branch and dealer concentration and
the DPD roll-rate between the last two tapes.

Audit risk: exceptions by analytic group and severity, by branch and product, amount at risk
by group, and the analytics with the most exceptions.
"""

from __future__ import annotations

from typing import Any

import duckdb


def _rows(con: duckdb.DuckDBPyConnection, q: str) -> list[dict[str, Any]]:
    try:
        rel = con.sql(q)
        cols = rel.columns
        return [dict(zip(cols, r, strict=True)) for r in rel.fetchall()]
    except duckdb.Error:
        return []  # the report behind this chart is not loaded


def _has(con: duckdb.DuckDBPyConnection, view: str) -> bool:
    """Whether ``view`` exists and has rows (a report not loaded has an empty view)."""
    try:
        return bool(con.execute(f"SELECT 1 FROM {view} LIMIT 1").fetchall())
    except duckdb.Error:
        return False


LATEST = "(SELECT max(tape) FROM v_ead)"


def kpis(con) -> dict[str, Any]:
    r = _rows(
        con,
        f"""SELECT count(*) AS loans, sum(outstanding_principal) AS pos,
                   sum(outstanding_principal) FILTER (WHERE npa_flag OR dpd > 90) AS gnpa,
                   sum(outstanding_principal) FILTER (WHERE dpd BETWEEN 1 AND 90) AS sma,
                   sum(provision_amount) AS provision,
                   sum(outstanding_principal * roi_pct) / nullif(sum(outstanding_principal), 0)
                     AS wroi,
                   avg(outstanding_principal) AS avg_pos
            FROM v_ead WHERE tape = {LATEST} AND outstanding_principal > 0""",
    )
    return r[0] if r else {}


def stage_mix(con) -> list[dict]:
    return _rows(
        con,
        """SELECT tape, coalesce(upper(stage), 'UNSTAGED') AS stage,
                  sum(outstanding_principal) AS pos
           FROM v_ead WHERE outstanding_principal > 0 GROUP BY 1, 2 ORDER BY 1, 2""",
    )


def monthly_flows(con) -> list[dict]:
    """Disbursed and collected per month (amount and count), and principal collected."""
    d = _rows(
        con,
        """SELECT strftime(date_trunc('month', disbursement_date), '%Y-%m') AS month,
                  count(*) AS disb_n, sum(disbursed_amount) AS disb
           FROM v_loan WHERE disbursement_date IS NOT NULL GROUP BY 1""",
    )
    c = _rows(
        con,
        """SELECT strftime(date_trunc('month', receipt_date), '%Y-%m') AS month,
                  count(*) AS coll_n, sum(receipt_amount) AS coll,
                  sum(principal_allocated) AS coll_p
           FROM silver_collection_report WHERE receipt_date IS NOT NULL GROUP BY 1""",
    )
    due = _rows(
        con,
        """SELECT strftime(date_trunc('month', due_date), '%Y-%m') AS month,
                  sum(emi_amount) AS demand
           FROM silver_repayment_schedule WHERE due_date IS NOT NULL GROUP BY 1""",
    )
    months: dict[str, dict] = {}
    for src in (d, c, due):
        for r in src:
            months.setdefault(r["month"], {"month": r["month"]}).update(r)
    out = sorted(months.values(), key=lambda r: r["month"])
    # Keep the months the collections cover (the schedule runs years ahead).
    if c:
        lo, hi = min(r["month"] for r in c), max(r["month"] for r in c)
        lo = min(lo, min((r["month"] for r in d), default=lo))
        out = [r for r in out if lo <= r["month"] <= hi]
    for r in out:
        dem, col = r.get("demand"), r.get("coll")
        r["efficiency_pct"] = float(col) / float(dem) * 100 if dem and col else None
    return out


def yield_trend(con) -> list[dict]:
    return _rows(
        con,
        """WITH e AS (
             SELECT tape, sum(outstanding_principal) AS pos,
                    sum(outstanding_principal * roi_pct) / nullif(sum(outstanding_principal), 0)
                      AS wroi
             FROM v_ead GROUP BY 1),
           i AS (SELECT tape, sum(interest_income) AS income FROM v_int GROUP BY 1)
           SELECT e.tape, e.pos, e.wroi, i.income,
                  i.income / nullif((e.pos + lag(e.pos) OVER (ORDER BY e.tape)) / 2, 0)
                    * 365 / nullif(date_diff('day', lag(e.tape) OVER (ORDER BY e.tape), e.tape), 0)
                    * 100 AS yield_pct
           FROM e LEFT JOIN i USING (tape) ORDER BY 1""",
    )


def _buckets(con, col: str, edges: list[float], label_fmt) -> list[dict]:
    cases = []
    for lo, hi in zip([None, *edges], [*edges, None], strict=True):
        if lo is None:
            cond, lab = f"{col} < {hi}", f"< {label_fmt(hi)}"
        elif hi is None:
            cond, lab = f"{col} >= {lo}", f"{label_fmt(lo)}+"
        else:
            cond, lab = f"{col} >= {lo} AND {col} < {hi}", f"{label_fmt(lo)}-{label_fmt(hi)}"
        cases.append((cond, lab))
    expr = "CASE " + " ".join(f"WHEN {c} THEN {i}" for i, (c, _) in enumerate(cases)) + " END"
    rows = _rows(
        con,
        f"""SELECT {expr} AS b, count(*) AS loans, sum(disbursed_amount) AS amount
            FROM v_loan WHERE {col} IS NOT NULL GROUP BY 1 ORDER BY 1""",
    )
    return [{"bucket": cases[int(r["b"])][1], **{k: r[k] for k in ("loans", "amount")}}
            for r in rows if r["b"] is not None]  # fmt: skip


def _lakh(v: float) -> str:
    return f"₹{v / 1e5:g}L" if v < 1e7 else f"₹{v / 1e7:g}Cr"


def distributions(con) -> dict[str, list[dict]]:
    return {
        "ticket": _buckets(
            con,
            "disbursed_amount",
            [25_000, 50_000, 100_000, 250_000, 500_000, 1_000_000, 2_500_000],
            _lakh,
        ),  # fmt: skip
        "roi": _buckets(con, "roi_pct", [10, 12, 14, 16, 18, 20, 24], lambda v: f"{v:g}%"),
        "tenure": _buckets(con, "tenure_months", [12, 24, 36, 48, 60, 84], lambda v: f"{v:g}m"),
    }


def vintage(con) -> list[dict]:
    """Share of each disbursement quarter's POS that is 30+ / 90+ DPD on the latest tape."""
    return _rows(
        con,
        f"""SELECT year(l.disbursement_date) || '-Q' || quarter(l.disbursement_date) AS vintage,
                   count(*) AS loans, sum(e.outstanding_principal) AS pos,
                   100.0 * sum(e.outstanding_principal) FILTER (WHERE e.dpd >= 30)
                     / nullif(sum(e.outstanding_principal), 0) AS dpd30_pct,
                   100.0 * sum(e.outstanding_principal) FILTER (WHERE e.dpd >= 90)
                     / nullif(sum(e.outstanding_principal), 0) AS dpd90_pct
            FROM v_ead e JOIN v_loan l USING (lan)
            WHERE e.tape = {LATEST} AND l.disbursement_date IS NOT NULL
            GROUP BY 1 ORDER BY 1""",
    )


def concentration(con, col: str, top: int = 12) -> list[dict]:
    return _rows(
        con,
        f"""WITH t AS (SELECT {col} AS k, count(*) AS loans, sum(outstanding_principal) AS pos,
                       100.0 * sum(outstanding_principal) FILTER (WHERE npa_flag OR dpd > 90)
                         / nullif(sum(outstanding_principal), 0) AS npa_pct
                       FROM v_ead e WHERE tape = {LATEST} AND {col} IS NOT NULL GROUP BY 1)
            SELECT k, loans, pos, npa_pct, 100.0 * pos / sum(pos) OVER () AS share_pct
            FROM t ORDER BY pos DESC LIMIT {top}""",
    )


def dealer_concentration(con, top: int = 12) -> list[dict]:
    return _rows(
        con,
        f"""WITH t AS (SELECT l.dealer_code AS k, count(*) AS loans,
                       sum(e.outstanding_principal) AS pos,
                       100.0 * sum(e.outstanding_principal) FILTER (WHERE e.dpd >= 30)
                         / nullif(sum(e.outstanding_principal), 0) AS dpd30_pct
                       FROM v_ead e JOIN v_loan l USING (lan)
                       WHERE e.tape = {LATEST} AND l.dealer_code IS NOT NULL GROUP BY 1)
            SELECT k, loans, pos, dpd30_pct, 100.0 * pos / sum(pos) OVER () AS share_pct
            FROM t ORDER BY pos DESC LIMIT {top}""",
    )


_BUCKET = """CASE WHEN dpd IS NULL OR dpd = 0 THEN '0' WHEN dpd <= 30 THEN '1-30'
                  WHEN dpd <= 60 THEN '31-60' WHEN dpd <= 90 THEN '61-90' ELSE '90+' END"""


def roll_rates(con) -> dict[str, Any]:
    """Where each DPD bucket's loans went between the last two tapes (counts)."""
    rows = _rows(
        con,
        f"""WITH t AS (SELECT tape FROM v_tapes ORDER BY tape DESC LIMIT 2),
                a AS (SELECT lan, {_BUCKET} AS b FROM v_ead WHERE tape = (SELECT min(tape) FROM t)),
                b AS (SELECT lan, {_BUCKET} AS b FROM v_ead WHERE tape = (SELECT max(tape) FROM t))
            SELECT a.b AS src, coalesce(b.b, 'Closed') AS dst, count(*) AS loans
            FROM a LEFT JOIN b USING (lan) GROUP BY 1, 2""",
    )
    tapes = _rows(con, "SELECT tape FROM v_tapes ORDER BY tape DESC LIMIT 2")
    return {"from": tapes[-1]["tape"] if len(tapes) == 2 else None,
            "to": tapes[0]["tape"] if tapes else None, "cells": rows}  # fmt: skip


# --------------------------------------------------------------------------- audit risk


def exception_views(con, run) -> dict[str, list[dict]]:
    """Exceptions of ``run`` by group and severity, branch, product and analytic."""
    from lekha.reporting.insights import exception_lan_sql
    from lekha.reporting.results import check_table

    rows = check_table(run)
    if not rows or run.exceptions.num_rows == 0:
        return {}
    con.register("_xr", run.exceptions)
    groups = {r["ref"]: r["group"] for r in rows}
    titles = {r["ref"]: r["title"] for r in rows}
    try:
        lan = exception_lan_sql("x")
        con.execute(
            f"""CREATE OR REPLACE TEMP TABLE _xd AS
                SELECT x.check_ref, x.severity, x.amount_at_risk, {lan} AS lan FROM _xr x"""
        ).fetchall()
        by_ref = _rows(
            con,
            """SELECT check_ref AS ref, count(*) AS n,
                      count(*) FILTER (WHERE severity = 'High') AS high,
                      count(*) FILTER (WHERE severity = 'Medium') AS medium,
                      count(*) FILTER (WHERE severity = 'Low') AS low,
                      sum(amount_at_risk) AS amount
               FROM _xd GROUP BY 1""",
        )
        by_group: dict[str, dict] = {}
        order = {}
        for r in rows:
            order.setdefault(r["group"], len(order))
        for r in by_ref:
            g = groups.get(r["ref"]) or "Other"
            t = by_group.setdefault(g, {"group": g, "high": 0, "medium": 0, "low": 0,
                                        "n": 0, "amount": 0.0})  # fmt: skip
            for k in ("high", "medium", "low", "n"):
                t[k] += r[k] or 0
            t["amount"] += float(r["amount"] or 0)
        dims = {}
        for dim in ("branch_code", "product_code"):
            dims[dim] = _rows(
                con,
                f"""SELECT l.{dim} AS k, count(*) AS n, count(DISTINCT x.lan) AS lans,
                           count(*) FILTER (WHERE x.severity = 'High') AS high
                    FROM _xd x JOIN v_loan l USING (lan) WHERE l.{dim} IS NOT NULL
                    GROUP BY 1 ORDER BY 2 DESC LIMIT 12""",
            )
        top = sorted(by_ref, key=lambda r: -(r["n"] or 0))[:12]
        for r in top:
            r["title"] = titles.get(r["ref"])
        return {
            "by_group": sorted(by_group.values(), key=lambda g: order.get(g["group"], 99)),
            "by_branch": dims["branch_code"],
            "by_product": dims["product_code"],
            "top_analytics": top,
        }
    finally:
        con.unregister("_xr")


def dashboard(con, run=None) -> dict[str, Any]:
    if not _has(con, "v_ead"):
        return {"available": False}
    out = {
        "available": True,
        "kpis": kpis(con),
        "stage_mix": stage_mix(con),
        "flows": monthly_flows(con),
        "yield": yield_trend(con),
        "distributions": distributions(con),
        "vintage": vintage(con),
        "branches": concentration(con, "branch_code"),
        "dealers": dealer_concentration(con),
        "roll": roll_rates(con),
        "exceptions": exception_views(con, run) if run is not None else {},
    }
    return out
