"""EI-01 EIR Recompute.

Each loan's cash flows: outflow on the disbursement date = disbursed amount - processing fee
+ DSA commission (directly attributable cost) - subvention received; inflows = the scheduled
EMIs on their due dates. The EIR is the XIRR of those flows, expressed as a nominal annual
rate compounded monthly (12 x the monthly rate), the convention loan systems report. Loans
whose system EIR differs by more than eir_tolerance_pct points are listed (High above three
times the tolerance).
"""

import numpy as np
import pyarrow as pa

REQUIRES = ["loan_master", "repayment_schedule", "eir_schedule"]
PARAMS = {"eir_tolerance_pct": 2.0}


def xirr(flows, years):
    """Annual rate r with sum(flows / (1 + r) ** years) = 0 (Newton, then bisection)."""
    r = 0.15
    for _ in range(100):
        d = (1 + r) ** years
        f = float(np.sum(flows / d))
        df = float(np.sum(-years * flows / (d * (1 + r))))
        if df == 0:
            break
        step = f / df
        r -= step
        if r <= -0.99:
            r = -0.5
        if abs(step) < 1e-12:
            return r
    lo, hi = -0.99, 10.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if np.sum(flows / (1 + mid) ** years) > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def run(ctx):
    rows = ctx.query("""
        WITH e AS (
          SELECT lan, arg_max(eir_pct, coalesce(as_on_date, _tape_date)) AS eir_pct,
                 arg_max(_row_no, coalesce(as_on_date, _tape_date)) AS row_no
          FROM silver_eir_schedule GROUP BY 1)
        SELECT l.lan, l.disbursed_amount, l.processing_fee, l.dsa_commission_amount,
               l.subvention_amount, e.eir_pct, e.row_no,
               list(s.emi_amount ORDER BY s.instalment_no) AS emis,
               list(date_diff('day', l.disbursement_date, s.due_date) ORDER BY s.instalment_no) AS days
        FROM e JOIN v_loan l USING (lan) JOIN silver_repayment_schedule s USING (lan)
        WHERE l.disbursed_amount > 0
        GROUP BY ALL
    """).to_pylist()
    tol = float(ctx.params["eir_tolerance_pct"])
    out = []
    for x in rows:
        if x["eir_pct"] is None or not x["emis"]:
            continue
        net = (
            float(x["disbursed_amount"])
            - float(x["processing_fee"] or 0)
            + float(x["dsa_commission_amount"] or 0)
            - float(x["subvention_amount"] or 0)
        )
        flows = np.array([-net] + [float(v) for v in x["emis"]])
        years = np.array([0.0] + [d / 365.0 for d in x["days"]])
        annual = xirr(flows, years)
        eir = round(12 * ((1 + annual) ** (1 / 12) - 1) * 100, 4)
        diff = round(float(x["eir_pct"]) - eir, 4)
        if abs(diff) > tol:
            out.append(
                {
                    "entity_id": x["lan"],
                    "expected": eir,
                    "actual": float(x["eir_pct"]),
                    "difference": diff,
                    "amount_at_risk": x["disbursed_amount"],
                    "source_row_no": x["row_no"],
                    "reason": "system EIR differs from the XIRR of the loan's own cash flows",
                    "severity": "High" if abs(diff) > 3 * tol else "Medium",
                }
            )
    schema = pa.schema(
        [
            ("entity_id", pa.string()),
            ("expected", pa.float64()),
            ("actual", pa.float64()),
            ("difference", pa.float64()),
            ("amount_at_risk", pa.decimal128(18, 2)),
            ("source_row_no", pa.int64()),
            ("reason", pa.string()),
            ("severity", pa.string()),
        ]
    )
    return pa.Table.from_pylist(out, schema=schema)
