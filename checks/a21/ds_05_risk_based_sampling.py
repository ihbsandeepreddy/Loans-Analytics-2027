"""DS-05 Risk-based Sampling.

Each live loan gets a risk score from the exceptions raised on it by the other analytics in
the same run (basic and advanced; run them together), or, when this check runs on its own,
by the latest earlier run: each High exception counts severity_weights["High"], Medium and
Low their weights. The sample_size_risk highest-scoring loans are selected for file review,
plus a monetary-unit sample of sample_size_mus loans from the rest (systematic, fixed
interval on cumulative principal in LAN order, starting at half an interval, so the
selection can be re-performed). The method and parameters are in each row.
"""

from pathlib import Path

import pyarrow as pa

from lekha.checks.raw import DataNotAvailable

REQUIRES = ["ead"]
PARAMS = {
    "severity_weights": {"High": 5, "Medium": 3, "Low": 1},
    "sample_size_risk": 25,
    "sample_size_mus": 25,
}
_COLS = ["check_ref", "entity_type", "entity_id", "severity"]


def _exceptions(ctx):
    """Register ``_ds05_exc`` (check_ref, entity_type, entity_id, severity)."""
    tables = [
        r.exceptions.select(_COLS).cast(pa.schema([(c, pa.string()) for c in _COLS]))
        for ref, r in ctx.results.items()
        if ref != "DS-05" and r.exceptions is not None and r.exceptions.num_rows
    ]
    if tables:
        ctx.con.register("_ds05_exc", pa.concat_tables(tables))
        return
    res = Path(ctx.engagement.root) / "results"
    runs = sorted(
        (p for p in res.glob("run_id=*") if (p / "exceptions.parquet").exists()),
        key=lambda p: p.stat().st_mtime,
    )
    if not runs:
        raise DataNotAvailable("no exceptions to score loans from: run the other analytics first")
    path = (runs[-1] / "exceptions.parquet").as_posix().replace("'", "''")
    ctx.con.execute(
        f"CREATE OR REPLACE TEMP VIEW _ds05_exc AS SELECT {', '.join(_COLS)} FROM read_parquet('{path}')"
    ).fetchall()


def run(ctx):
    w = ctx.params["severity_weights"]
    _exceptions(ctx)
    nr, nm = int(ctx.params["sample_size_risk"]), int(ctx.params["sample_size_mus"])
    out = ctx.query(f"""
    WITH x AS (
      SELECT entity_id AS lan, sum(CASE severity WHEN 'High' THEN {float(w.get("High", 5))}
                                               WHEN 'Medium' THEN {float(w.get("Medium", 3))}
                                               ELSE {float(w.get("Low", 1))} END) AS score,
             count(DISTINCT check_ref) AS analytics, string_agg(DISTINCT check_ref, ', ' ORDER BY check_ref) AS refs
      FROM _ds05_exc WHERE entity_type = 'lan' AND check_ref <> 'DS-05' GROUP BY 1),
    e AS (SELECT e.lan, e.outstanding_principal, e._row_no, coalesce(x.score, 0) AS score, x.analytics, x.refs
          FROM v_ead e LEFT JOIN x USING (lan) WHERE e.tape = {{{{as_on_date}}}} AND e.outstanding_principal > 0),
    r AS (SELECT *, row_number() OVER (ORDER BY score DESC, outstanding_principal DESC, lan) AS rk FROM e),
    top AS (SELECT * FROM r WHERE rk <= {nr} AND score > 0),
    rest AS (SELECT *, sum(outstanding_principal) OVER (ORDER BY lan) AS cum,
                    sum(outstanding_principal) OVER () / {max(nm, 1)} AS step
             FROM r WHERE lan NOT IN (SELECT lan FROM top)),
    mus AS (SELECT * FROM rest WHERE floor((cum - step / 2) / step) > floor((cum - outstanding_principal - step / 2) / step))
    SELECT lan AS entity_id, 'lan' AS entity_type, score AS risk_score, analytics AS analytics_flagged, refs AS flagged_by,
           'risk-based' AS selection, outstanding_principal AS amount_at_risk,
           'selected for file review: highest risk score' AS reason, 'Medium' AS severity, _row_no AS source_row_no
    FROM top
    UNION ALL
    SELECT lan, 'lan', score, analytics, refs, 'monetary unit (interval ' || round(step, 0) || ')', outstanding_principal,
           'selected for file review: monetary-unit sample of the rest', 'Low', _row_no
    FROM mus WHERE {nm} > 0
    """)
    try:
        ctx.con.unregister("_ds05_exc")
    except Exception:  # noqa: BLE001 - a temp view, not a registered table
        ctx.con.execute("DROP VIEW IF EXISTS _ds05_exc").fetchall()
    return out
