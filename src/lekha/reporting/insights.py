"""Analyses behind the Excel analytics workbook (and the app's screens).

All of it runs in DuckDB over the engagement catalog, so it scales with the data:

* :func:`loan_profiles` - the terms every exception row carries: LAN, unique (customer) ID,
  customer name, sanction / disbursement dates and amounts, EMI, tenure and the balance
  tenure recomputed at the as-on date.
* :func:`control_totals` - rows and amount totals of every file, to cross-check with the
  client's own reports and the GL.
* :func:`data_profile` - per report, file and column: filled, missing, distinct, min, max,
  total, negatives and zeros: a bird's-eye view of the data and of its completeness.
* :func:`trend_table` - period-wise portfolio attributes (months / quarters as columns),
  with the roll-forward and income reasonableness that tie the reports together.
* :func:`lan_scores` / :func:`customer_risk` / :func:`select_sample` - a traceable risk
  score per LAN and customer, the top-N high-risk customers, and the TOC/TOD sample.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

import duckdb
import pandas as pd
import pyarrow as pa

from lekha.dictionary import load_dictionary
from lekha.storage import Engagement, Manifest
from lekha.types import DataType, cast_sql, quote_ident, sql_str

#: Standard column holding each exception's record, by the analytic's entity type.
ENTITY_COLUMN = {
    "lan": "lan",
    "customer": "customer_id",
    "receipt": "receipt_no",
    "asset": "asset_id",
    "utr": "utr_no",
    "dealer": "dealer_code",
    "branch": "branch_code",
    "product": "product_code",
    "transaction": "transaction_id",
    "gl_code": "gl_code",
    "counterparty": "counterparty",
    "segment": "segment",
    "portfolio": "portfolio",
    "report": "report",
    "product|date": "product_code | date",
    "agent|date": "agent_id | date",
    "customer_day": "customer_id | date",
    "loan_month": "lan | month",
}

#: Loan terms shown beside every LAN (feedback point 10), in this order.
PROFILE_COLUMNS = (
    ("lan", "LAN"),
    ("customer_id", "Unique ID (customer_id)"),
    ("customer_name", "Customer Name"),
    ("product_code", "Product"),
    ("branch_code", "Branch"),
    ("sanction_date", "Sanction Date"),
    ("disbursement_date", "Disbursement Date"),
    ("sanction_amount", "Sanction Amount"),
    ("disbursed_amount", "Disbursed Amount"),
    ("emi_amount", "EMI Amount"),
    ("tenure_months", "Tenure (months)"),
    ("balance_tenure_months", "Balance Tenure (recomputed, months)"),
    ("outstanding_principal", "POS (latest tape)"),
    ("dpd", "DPD (latest tape)"),
    ("stage", "Stage"),
)


def entity_column(entity_type: str | None) -> str:
    return ENTITY_COLUMN.get(entity_type or "", entity_type or "record")


def exception_lan_sql(alias: str = "x") -> str:
    """The LAN an exception belongs to: its entity for loan-level analytics, else the
    ``lan`` its detail fields name."""
    return (
        f"CASE WHEN {alias}.entity_type = 'lan' THEN {alias}.entity_id "
        f"ELSE json_extract_string({alias}.details, '$.lan') END"
    )


def finding_text(reason: str | None, expected: Any, actual: Any, details: str | None) -> str:
    """One plain sentence for an exception: its reason, else expected against actual."""
    parts: list[str] = []
    if reason:
        r = str(reason).strip().rstrip(".")
        parts.append(r[:1].upper() + r[1:] + ".")
    if expected not in (None, "") or actual not in (None, ""):
        parts.append(
            f"Expected {expected if expected not in (None, '') else '-'}, found "
            f"{actual if actual not in (None, '') else '-'}."
        )
    if not parts and details:
        try:
            d = json.loads(details)
            parts.append("; ".join(f"{k}: {v}" for k, v in d.items() if v is not None)[:300])
        except ValueError:
            pass
    return " ".join(parts)


# --------------------------------------------------------------------------- profiles


def customer_names(e: Engagement, con: duckdb.DuckDBPyConnection) -> pa.Table | None:
    """``customer_id`` to the customer's name as the client's file wrote it.

    Silver keeps names tokenised; the name is read from the Customer Master's Bronze file
    (the client's own text), matching IDs the way Silver standardises them.
    """
    spec = load_dictionary().report("customer_master")
    parts = []
    for r in Manifest.read(e).current_loads("customer_master"):
        src = {m.standard: m.source for m in r.mapping if m.standard}
        if "customer_id" not in src or "customer_name" not in src:
            continue
        cid = cast_sql(
            quote_ident(src["customer_id"]), spec.column("customer_id").data_type, "customer_id"
        )
        nm = f"trim({quote_ident(src['customer_name'])})"
        path = sql_str(str((e.root / r.bronze_path).resolve()))
        parts.append(
            f"SELECT {cid} AS customer_id, {nm} AS customer_name, _tape_date "
            f"FROM read_parquet({path}, hive_partitioning=false)"
        )
    if not parts:
        return None
    q = " UNION ALL BY NAME ".join(parts)
    return con.sql(
        f"""SELECT customer_id, arg_max(customer_name, _tape_date) AS customer_name
            FROM ({q}) WHERE customer_id IS NOT NULL GROUP BY customer_id"""
    ).to_arrow_table()


def install_profiles(
    e: Engagement, con: duckdb.DuckDBPyConnection, as_on: date | None, names: bool = True
) -> None:
    """Create ``_profile`` (one row per LAN, :data:`PROFILE_COLUMNS`) on ``con``."""
    as_on_sql = f"DATE {sql_str(as_on.isoformat())}" if as_on else "current_date"
    nm = customer_names(e, con) if names else None
    if nm is not None:
        con.register("_names", nm)
        name_join = "LEFT JOIN _names n ON n.customer_id = l.customer_id"
        name_col = "n.customer_name"
    else:
        name_join, name_col = "", "CAST(NULL AS VARCHAR)"
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE _profile AS
        WITH last_ead AS (
            SELECT * EXCLUDE (_rn) FROM (
              SELECT lan, outstanding_principal, dpd, stage, npa_flag, product_code AS ead_product,
                     branch_code AS ead_branch, customer_id AS ead_customer,
                     row_number() OVER (PARTITION BY lan ORDER BY tape DESC) AS _rn
              FROM v_ead WHERE lan IS NOT NULL AND tape <= {as_on_sql}) WHERE _rn = 1)
        SELECT coalesce(l.lan, a.lan) AS lan,
               coalesce(l.customer_id, a.ead_customer) AS customer_id,
               {name_col} AS customer_name,
               coalesce(l.product_code, a.ead_product) AS product_code,
               coalesce(l.branch_code, a.ead_branch) AS branch_code,
               l.sanction_date, l.disbursement_date, l.sanction_amount, l.disbursed_amount,
               l.emi_amount, l.tenure_months,
               CASE WHEN l.tenure_months IS NULL THEN NULL
                    WHEN coalesce(a.outstanding_principal, 1) = 0 THEN 0
                    ELSE greatest(0, least(l.tenure_months, l.tenure_months - CASE
                      WHEN coalesce(l.first_emi_date, l.disbursement_date + INTERVAL 1 MONTH)
                           > {as_on_sql} THEN 0
                      ELSE mdiff(coalesce(l.first_emi_date,
                                          l.disbursement_date + INTERVAL 1 MONTH), {as_on_sql})
                           + 1 END)) END AS balance_tenure_months,
               a.outstanding_principal, a.dpd, a.stage, coalesce(a.npa_flag, false) AS npa_flag
        FROM v_loan l FULL OUTER JOIN last_ead a ON a.lan = l.lan
        {name_join}"""
    ).fetchall()
    if nm is not None:
        con.unregister("_names")


# --------------------------------------------------------------------------- data summary


def control_totals(e: Engagement) -> pd.DataFrame:
    """One row per current file and amount column: rows received / loaded / rejected and
    the column's total, for cross-checking with other data (feedback point 6)."""
    d = load_dictionary()
    rows = []
    for r in sorted(Manifest.read(e).current_loads(), key=lambda x: (x.report, x.as_on_date)):
        name = d.report(r.report).name if r.report in {x.slug for x in d.reports} else r.report
        base = {
            "Report": name,
            "File": r.source_name,
            "Tape date": r.as_on_date,
            "Rows received": r.rows_bronze,
            "Rows loaded": r.rows_silver,
            "Rows rejected": r.rows_rejected,
            "Duplicate keys": r.duplicate_keys,
        }
        if not r.control_totals:
            rows.append({**base, "Amount column": None, "Total": None})
        for col, v in r.control_totals.items():
            rows.append({**base, "Amount column": col, "Total": v})
    return pd.DataFrame(rows)


def data_profile(e: Engagement, con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Per report, file and standard column: whether the file had it, filled / missing
    counts, missing %, distinct values, min, max, total, negatives and zeros (point 18)."""
    d = load_dictionary()
    loads = Manifest.read(e).current_loads()
    out: list[dict] = []
    by_report: dict[str, list] = {}
    for r in loads:
        if r.status == "silver" and r.silver_path:
            by_report.setdefault(r.report, []).append(r)
    for slug, recs in sorted(by_report.items()):
        spec = d.report(slug)
        cols = [c for c in spec.columns]
        aggs = []
        for i, c in enumerate(cols):
            q = quote_ident(c.name)
            aggs.append(f"count({q}) AS f{i}")
            aggs.append(f"approx_count_distinct({q}) AS d{i}")
            if c.data_type in (DataType.AMOUNT, DataType.INTEGER, DataType.RATE):
                aggs += [
                    f"CAST(min({q}) AS VARCHAR) AS mn{i}",
                    f"CAST(max({q}) AS VARCHAR) AS mx{i}",
                    f"CAST(sum({q}) AS VARCHAR) AS s{i}",
                    f"count(*) FILTER (WHERE {q} < 0) AS ng{i}",
                    f"count(*) FILTER (WHERE {q} = 0) AS z{i}",
                ]
            elif c.data_type is DataType.DATE:
                aggs += [
                    f"CAST(min({q}) AS VARCHAR) AS mn{i}",
                    f"CAST(max({q}) AS VARCHAR) AS mx{i}",
                ]
        try:
            res = con.sql(
                f"SELECT _load_id, count(*) AS n, {', '.join(aggs)} "
                f"FROM {quote_ident('silver_' + slug)} GROUP BY _load_id"
            ).df()
        except duckdb.Error:
            continue
        for rec in recs:
            row = res[res._load_id == rec.load_id]
            if row.empty:
                continue
            row = row.iloc[0]
            n = int(row.n)
            mapped = {m.standard for m in rec.mapping if m.standard}
            for i, c in enumerate(cols):
                filled = int(row[f"f{i}"])
                if c.name not in mapped and filled == 0:
                    continue
                out.append(
                    {
                        "Report": spec.name,
                        "File": rec.source_name,
                        "Tape date": rec.as_on_date,
                        "Column (standard)": c.name,
                        "Type": c.data_type.value,
                        "In file": "Yes" if c.name in mapped else "No",
                        "Rows": n,
                        "Filled": filled,
                        "Missing": n - filled,
                        "Missing %": round((n - filled) * 100.0 / n, 2) if n else None,
                        "Distinct (approx.)": int(row[f"d{i}"]),
                        "Min": row.get(f"mn{i}"),
                        "Max": row.get(f"mx{i}"),
                        "Total": row.get(f"s{i}"),
                        "Negatives": row.get(f"ng{i}"),
                        "Zeros": row.get(f"z{i}"),
                    }
                )
    df = pd.DataFrame(out)
    if not df.empty:
        for k in ("Min", "Max", "Total"):
            df[k] = df[k].where(df[k].notna(), None)
    return df


# --------------------------------------------------------------------------- trends


def _period_ranges(periods: list[dict]) -> list[dict]:
    """Each period with the date range its flows (disbursements, collections) belong to.
    A one-tape period runs from the day after the previous tape."""
    out = []
    prev_end = None
    for p in periods:
        st, en = p["start"], p["end"]
        if st == en and p.get("tapes") == [en]:
            st = (prev_end + timedelta(days=1)) if prev_end else en.replace(day=1)
        out.append({**p, "flow_start": st, "flow_end": en})
        prev_end = en
    return out


def trend_table(con: duckdb.DuckDBPyConnection, periods: list[dict]) -> list[dict]:
    """Base attributes per period: ``[{"key", "label", "kind", "values": [...]}]``.

    Stock figures come from each period's closing EAD tape; flows (disbursements,
    collections, income, write-offs, closures) are summed over the period's dates.
    """
    ps = [p for p in _period_ranges(periods) if p.get("closing_tape")]
    if not ps:
        return []

    def one(q: str) -> Any:
        try:
            v = con.execute(q).fetchall()[0][0]
        except duckdb.Error:
            return None
        return float(v) if v is not None and not isinstance(v, int) else v

    rows: list[dict] = []

    def add(key, label, kind, fn):
        rows.append({"key": key, "label": label, "kind": kind, "values": [fn(p) for p in ps]})

    def ead(p, expr, where="TRUE"):
        t = sql_str(p["closing_tape"].isoformat())
        return one(f"SELECT {expr} FROM v_ead WHERE tape = DATE {t} AND ({where})")

    def flow(table, col, date_col, p, agg="sum"):
        a, b = sql_str(p["flow_start"].isoformat()), sql_str(p["flow_end"].isoformat())
        return one(
            f"SELECT {agg}({col}) FROM {table} WHERE {date_col} BETWEEN DATE {a} AND DATE {b}"
        )

    def interest(p):
        a, b = sql_str(p["flow_start"].isoformat()), sql_str(p["flow_end"].isoformat())
        return one(
            f"SELECT sum(interest_income) FROM v_int WHERE tape BETWEEN DATE {a} AND DATE {b}"
        )

    add("days", "Days in period", "count", lambda p: (p["flow_end"] - p["flow_start"]).days + 1)
    add(
        "loans",
        "Live loans (POS > 0)",
        "count",
        lambda p: ead(p, "count(*)", "coalesce(outstanding_principal,0) > 0"),
    )
    add(
        "pos",
        "Principal outstanding (POS)",
        "amount",
        lambda p: ead(p, "sum(outstanding_principal)"),
    )
    add("overdue", "Overdue amount", "amount", lambda p: ead(p, "sum(overdue_amount)"))
    add(
        "sma",
        "POS 1-90 DPD (SMA)",
        "amount",
        lambda p: ead(p, "sum(outstanding_principal)", "dpd BETWEEN 1 AND 90"),
    )
    add(
        "gnpa",
        "Gross NPA (POS of NPA loans)",
        "amount",
        lambda p: ead(p, "sum(outstanding_principal)", "npa_flag"),
    )
    add(
        "stage2",
        "Stage 2 POS",
        "amount",
        lambda p: ead(
            p, "sum(outstanding_principal)", "upper(stage) IN ('STAGE2','STAGE 2','2','S2')"
        ),
    )
    add(
        "stage3",
        "Stage 3 POS",
        "amount",
        lambda p: ead(
            p, "sum(outstanding_principal)", "upper(stage) IN ('STAGE3','STAGE 3','3','S3')"
        ),
    )
    add("provision", "Provision (ECL)", "amount", lambda p: ead(p, "sum(provision_amount)"))
    add(
        "wroi",
        "Weighted ROI %",
        "rate",
        lambda p: ead(
            p, "sum(outstanding_principal * roi_pct) / nullif(sum(outstanding_principal), 0)"
        ),
    )
    add(
        "disb",
        "Disbursed in period",
        "amount",
        lambda p: flow("v_loan", "disbursed_amount", "disbursement_date", p),
    )
    add(
        "disb_n",
        "Loans disbursed in period",
        "count",
        lambda p: flow("v_loan", "lan", "disbursement_date", p, "count"),
    )
    add(
        "coll",
        "Collections in period",
        "amount",
        lambda p: flow("silver_collection_report", "receipt_amount", "receipt_date", p),
    )
    add(
        "coll_p",
        "Principal collected in period",
        "amount",
        lambda p: flow("silver_collection_report", "principal_allocated", "receipt_date", p),
    )
    add("income", "Interest income in period", "amount", interest)
    add(
        "wo",
        "Written off in period",
        "amount",
        lambda p: flow("silver_write_off_register", "write_off_amount", "write_off_date", p),
    )
    add(
        "closed",
        "Loans closed in period",
        "count",
        lambda p: flow("silver_closed_loan_list", "lan", "closure_date", p, "count"),
    )
    keep = [r for r in rows if r["key"] == "days" or any(v not in (None, 0) for v in r["values"])]
    for r in keep:
        r["periods"] = [p["name"] for p in ps]
        r["closing_tapes"] = [p["closing_tape"] for p in ps]
    return keep


# --------------------------------------------------------------------------- risk


def install_exceptions(con: duckdb.DuckDBPyConnection, exceptions: pa.Table) -> None:
    con.register("_xraw", exceptions)
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE _x AS
            SELECT *, {exception_lan_sql("_xraw")} AS lan_key,
                   CASE WHEN entity_type = 'customer' THEN entity_id
                        ELSE json_extract_string(details, '$.customer_id') END AS cust_key
            FROM _xraw"""
    ).fetchall()
    con.unregister("_xraw")


def lan_scores(con: duckdb.DuckDBPyConnection, scoring: dict) -> None:
    """Create ``_lan_risk``: one row per LAN in ``_profile`` with its score components.

    Score = severity points of its exceptions + points per distinct analytic flagged +
    amount at risk (points per lakh, capped) + NPA points + DPD points (per 30 days).
    Every component is a column, so the score is traceable.
    """
    sp = scoring["severity_points"]
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE _lan_risk AS
        WITH x AS (
          SELECT lan_key AS lan,
                 count(*) AS exceptions,
                 count(*) FILTER (WHERE severity = 'High') AS high,
                 count(*) FILTER (WHERE severity = 'Medium') AS medium,
                 count(*) FILTER (WHERE severity = 'Low') AS low,
                 count(DISTINCT check_ref) AS analytics,
                 string_agg(DISTINCT check_ref, ', ' ORDER BY check_ref) AS refs,
                 coalesce(sum(amount_at_risk), 0) AS amount_at_risk
          FROM _x WHERE lan_key IS NOT NULL GROUP BY lan_key)
        SELECT p.*, coalesce(x.exceptions, 0) AS exceptions, coalesce(x.high, 0) AS high,
               coalesce(x.medium, 0) AS medium, coalesce(x.low, 0) AS low,
               coalesce(x.analytics, 0) AS analytics, x.refs,
               coalesce(x.amount_at_risk, 0) AS amount_at_risk,
               coalesce(x.high,0) * {float(sp.get("High", 10))}
                 + coalesce(x.medium,0) * {float(sp.get("Medium", 5))}
                 + coalesce(x.low,0) * {float(sp.get("Low", 2))} AS pts_severity,
               coalesce(x.analytics, 0) * {float(scoring["analytic_points"])} AS pts_analytics,
               least({float(scoring["amount_points_cap"])},
                     coalesce(x.amount_at_risk, 0) / 100000.0
                       * {float(scoring["amount_points_per_lakh"])}) AS pts_amount,
               CASE WHEN p.npa_flag THEN {float(scoring["npa_points"])} ELSE 0 END AS pts_npa,
               floor(greatest(coalesce(p.dpd, 0), 0) / 30.0)
                 * {float(scoring["dpd_points_per_30"])} AS pts_dpd
        FROM _profile p LEFT JOIN x USING (lan)"""
    ).fetchall()
    con.execute(
        """CREATE OR REPLACE TEMP TABLE _lan_risk AS
           SELECT *, round(pts_severity + pts_analytics + pts_amount + pts_npa + pts_dpd, 1)
                     AS risk_score,
                  CASE WHEN high > 0 OR npa_flag THEN 'High'
                       WHEN exceptions > 0 OR coalesce(dpd, 0) > 30 THEN 'Medium'
                       ELSE 'Low' END AS risk_rating
           FROM _lan_risk"""
    ).fetchall()


def customer_risk(con: duckdb.DuckDBPyConnection, top_n: int, scoring: dict) -> pd.DataFrame:
    """The ``top_n`` customers by risk score, with every component (point 15)."""
    sp = scoring["severity_points"]
    return con.sql(
        f"""WITH c AS (
              SELECT customer_id, any_value(customer_name) AS customer_name,
                     count(*) AS loans, count(*) FILTER (WHERE exceptions > 0) AS loans_flagged,
                     sum(coalesce(outstanding_principal, 0)) AS pos,
                     max(coalesce(dpd, 0)) AS max_dpd, bool_or(npa_flag) AS any_npa,
                     sum(exceptions) AS loan_exceptions, sum(high) AS high,
                     sum(amount_at_risk) AS amount_at_risk,
                     sum(pts_severity) AS pts_severity, sum(pts_amount) AS pts_amount,
                     max(pts_npa) AS pts_npa, max(pts_dpd) AS pts_dpd,
                     string_agg(DISTINCT refs, ', ') AS loan_refs,
                     string_agg(lan, ', ' ORDER BY risk_score DESC) FILTER (WHERE exceptions > 0)
                       AS flagged_lans
              FROM _lan_risk WHERE customer_id IS NOT NULL GROUP BY customer_id),
            cx AS (
              SELECT cust_key AS customer_id, count(*) AS customer_exceptions,
                     sum(CASE severity WHEN 'High' THEN {float(sp.get("High", 10))}
                                       WHEN 'Medium' THEN {float(sp.get("Medium", 5))}
                                       ELSE {float(sp.get("Low", 2))} END) AS pts_customer,
                     string_agg(DISTINCT check_ref, ', ') AS customer_refs
              FROM _x WHERE cust_key IS NOT NULL AND lan_key IS NULL GROUP BY cust_key),
            refs AS (SELECT customer_id, count(DISTINCT r) AS analytics FROM (
                       SELECT customer_id, unnest(string_split(loan_refs, ', ')) AS r FROM c
                       UNION ALL
                       SELECT customer_id, unnest(string_split(customer_refs, ', ')) FROM cx)
                     WHERE r <> '' GROUP BY customer_id)
            SELECT c.customer_id, c.customer_name, c.loans, c.loans_flagged, c.pos, c.max_dpd,
                   c.any_npa, c.loan_exceptions, coalesce(cx.customer_exceptions, 0)
                     AS customer_exceptions, c.high, c.amount_at_risk,
                   coalesce(refs.analytics, 0) AS analytics,
                   c.pts_severity, coalesce(cx.pts_customer, 0) AS pts_customer_level,
                   coalesce(refs.analytics, 0) * {float(scoring["analytic_points"])}
                     AS pts_analytics,
                   c.pts_amount, c.pts_npa, c.pts_dpd,
                   round(c.pts_severity + coalesce(cx.pts_customer, 0)
                         + coalesce(refs.analytics, 0) * {float(scoring["analytic_points"])}
                         + c.pts_amount + c.pts_npa + c.pts_dpd, 1) AS risk_score,
                   concat_ws(', ', nullif(c.loan_refs, ''), cx.customer_refs) AS analytics_flagged,
                   c.flagged_lans
            FROM c LEFT JOIN cx USING (customer_id) LEFT JOIN refs USING (customer_id)
            WHERE c.loans_flagged > 0 OR cx.customer_exceptions > 0 OR c.any_npa
            ORDER BY risk_score DESC, c.pos DESC, c.customer_id
            LIMIT {int(top_n)}"""
    ).df()


def select_sample(con: duckdb.DuckDBPyConnection, n: int, check_order: list[str]) -> pd.DataFrame:
    """Pick ``n`` LANs for tests of control and detail (point 20), systematically:

    1. **Analytic coverage** - for each analytic with LAN-level exceptions (High severity
       analytics first, then in process order), the highest-scoring LAN not yet picked.
    2. **Product coverage** - for each product with no LAN picked yet, its riskiest LAN.
    3. **Risk ranking** - the highest risk scores among the remaining flagged LANs.
    4. **Clean loans** - if the sample is still short, unflagged loans spread across
       products in proportion to their POS (largest first), for a balanced TOD.

    A smaller ``n`` keeps the earlier steps; a larger one adds the later. Each LAN carries
    its risk rating and the basis for picking it.
    """
    lr = con.sql(
        "SELECT lan, product_code, risk_score, risk_rating, refs, high, exceptions, "
        "coalesce(outstanding_principal, 0) AS pos, npa_flag, dpd FROM _lan_risk "
        "WHERE lan IS NOT NULL"
    ).df()
    if lr.empty or n <= 0:
        return pd.DataFrame()
    lr = lr.sort_values(["risk_score", "pos", "lan"], ascending=[False, False, True])
    chosen: dict[str, str] = {}
    step: dict[str, int] = {}

    def take(lan: str, basis: str, s: int) -> None:
        if lan not in chosen and len(chosen) < n:
            chosen[lan] = basis
            step[lan] = s

    x = con.sql(
        "SELECT check_ref, lan_key AS lan, max(CASE severity WHEN 'High' THEN 3 "
        "WHEN 'Medium' THEN 2 ELSE 1 END) AS sev FROM _x WHERE lan_key IS NOT NULL "
        "GROUP BY ALL"
    ).df()
    order = {r: i for i, r in enumerate(check_order)}
    if not x.empty:
        sev_by_ref = x.groupby("check_ref").sev.max()
        refs = sorted(sev_by_ref.index, key=lambda r: (-sev_by_ref[r], order.get(r, 10**6)))
        score = dict(zip(lr.lan, lr.risk_score, strict=True))
        for ref in refs:
            cands = x[x.check_ref == ref].lan.tolist()
            cands.sort(key=lambda lan: (-score.get(lan, 0), lan))
            pick = next((c for c in cands if c not in chosen), None)
            if pick:
                take(pick, f"Covers exception in {ref}", 1)
    for prod, g in lr.groupby(lr.product_code.fillna("(blank)"), sort=True):
        if not any(chosen.get(lan) for lan in g.lan if lan in chosen):
            take(g.iloc[0].lan, f"Product coverage: {prod}", 2)
    for r in lr[lr.exceptions > 0].itertuples():
        take(r.lan, f"Risk ranking: score {r.risk_score}", 3)
    if len(chosen) < n:
        clean = lr[(lr.exceptions == 0) & (~lr.lan.isin(list(chosen)))]
        if not clean.empty:
            share = clean.groupby(clean.product_code.fillna("(blank)")).pos.sum()
            share = share / share.sum() if share.sum() else share * 0 + 1 / len(share)
            left = n - len(chosen)
            quota = (share * left).round().astype(int).clip(lower=1)
            for prod, q in quota.items():
                g = clean[clean.product_code.fillna("(blank)") == prod].sort_values(
                    ["pos", "lan"], ascending=[False, True]
                )
                for lan in g.lan.head(q):
                    take(lan, f"Clean loan for TOD: {prod} (by POS)", 4)
            for lan in clean.sort_values(["pos", "lan"], ascending=[False, True]).lan:
                take(lan, "Clean loan for TOD (by POS)", 4)
    out = lr[lr.lan.isin(list(chosen))].copy()
    out["basis"] = out.lan.map(chosen)
    out["step"] = out.lan.map(step)
    out = out.sort_values(["step", "risk_score", "lan"], ascending=[True, False, True])
    out.insert(0, "sample_no", range(1, len(out) + 1))
    return out.reset_index(drop=True)


# --------------------------------------------------------------------------- observations


def _fmt_amt(v: float) -> str:
    a = abs(v)
    if a >= 1e7:
        return f"Rs {v / 1e7:,.2f} crore"
    if a >= 1e5:
        return f"Rs {v / 1e5:,.2f} lakh"
    return f"Rs {v:,.0f}"


def observations(trend: list[dict], groups: list[tuple], threshold_pct: float = 20.0) -> list[str]:
    """Plain-language points for the summary: how the book moved over the periods (from
    :func:`trend_table`) and where the exceptions sit (``groups``: (group, count, high))."""
    out: list[str] = []
    by = {r["key"]: r for r in trend}

    def first_last(k):
        vals = [v for v in (by.get(k) or {}).get("values", []) if v is not None]
        return (float(vals[0]), float(vals[-1])) if len(vals) >= 2 else None

    names = trend[0]["periods"] if trend else []
    span = f"from {names[0]} to {names[-1]}" if len(names) >= 2 else ""
    pos = first_last("pos")
    if pos and pos[0]:
        ch = (pos[1] - pos[0]) / pos[0] * 100
        out.append(f"Principal outstanding moved {span} by {ch:+.1f}% to {_fmt_amt(pos[1])}.")
    gn, ps = first_last("gnpa"), first_last("pos")
    if gn and ps and ps[0] and ps[1]:
        a, b = gn[0] / ps[0] * 100, gn[1] / ps[1] * 100
        word = "rose" if b > a + 0.005 else "fell" if b < a - 0.005 else "was flat"
        out.append(f"Gross NPA {word} {span}: {a:.2f}% to {b:.2f}% of POS.")
    s2 = first_last("stage2")
    if s2 and ps and ps[1]:
        out.append(f"Stage 2 is {s2[1] / ps[1] * 100:.2f}% of POS at the last period.")
    pv, gn2 = first_last("provision"), first_last("gnpa")
    if pv and gn2 and gn2[1]:
        out.append(f"Provision covers {pv[1] / gn2[1] * 100:.0f}% of Gross NPA at the last period.")
    for k in ("disb", "coll", "income", "loans"):
        r = by.get(k)
        vals = (r or {}).get("values") or []
        for i in range(1, len(vals)):
            a, b = vals[i - 1], vals[i]
            if a and b is not None and abs((float(b) - float(a)) / float(a) * 100) > threshold_pct:
                out.append(
                    f"{r['label']} changed {(float(b) - float(a)) / float(a) * 100:+.0f}% in "
                    f"{names[i]} against {names[i - 1]} (above the {threshold_pct:g}% swing "
                    "threshold): ask the client why."
                )
    ranked = sorted(groups, key=lambda g: (-(g[2] or 0), -(g[1] or 0)))[:3]
    if ranked and ranked[0][1]:
        parts = ", ".join(f"{g} ({n:,} exceptions, {h:,} High)" for g, n, h in ranked if n)
        out.append(f"Most exceptions, by severity: {parts}.")
    return out
