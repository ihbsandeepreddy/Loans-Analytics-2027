"""AC-13 APR Recompute.

APR = annual XIRR (actual/365) of the net amount disbursed (disbursed - processing fee -
insurance - other charges) against the scheduled EMIs. Compare with the APR in the Key
Fact Statement, and flag KFS charges that differ from the charges actually deducted.
"""

import numpy as np
import pyarrow as pa

REQUIRES = ["kfs", "loan_master", "repayment_schedule"]
PARAMS = {"apr_tolerance_pct": 0.05, "tolerance_abs": 1.0}


def xirr(flows: np.ndarray, years: np.ndarray) -> float:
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
        SELECT k.lan, k.kfs_apr_pct, k.processing_fee AS kfs_fee, k.insurance_amount AS kfs_ins,
               k.other_charges AS kfs_other, l.disbursed_amount, l.processing_fee,
               l.insurance_amount, l.other_charges, l.disbursement_date,
               list(s.emi_amount ORDER BY s.instalment_no) AS emis,
               list(date_diff('day', l.disbursement_date, s.due_date) ORDER BY s.instalment_no) AS days
        FROM silver_kfs k JOIN v_loan l USING (lan)
        JOIN silver_repayment_schedule s USING (lan)
        GROUP BY ALL
    """).to_pylist()
    tol = float(ctx.params["apr_tolerance_pct"])
    tol_abs = float(ctx.params["tolerance_abs"])
    out = []
    for x in rows:
        net = float(x["disbursed_amount"]) - sum(
            float(x[c] or 0) for c in ("processing_fee", "insurance_amount", "other_charges")
        )
        flows = np.array([-net] + [float(v) for v in x["emis"]])
        years = np.array([0.0] + [d / 365.0 for d in x["days"]])
        apr = round(xirr(flows, years) * 100, 4)
        kfs = float(x["kfs_apr_pct"]) if x["kfs_apr_pct"] is not None else None
        charge_diff = sum(
            abs(float(x[a] or 0) - float(x[b] or 0))
            for a, b in (("kfs_fee", "processing_fee"), ("kfs_ins", "insurance_amount"),
                         ("kfs_other", "other_charges"))
        )
        reasons = []
        if kfs is None or abs(apr - kfs) > tol:
            reasons.append("APR in KFS differs from recomputed XIRR")
        if charge_diff > tol_abs:
            reasons.append("charges deducted differ from the KFS")
        if reasons:
            out.append({
                "entity_id": x["lan"], "expected": apr, "actual": kfs,
                "difference": None if kfs is None else round(kfs - apr, 4),
                "amount_at_risk": x["disbursed_amount"], "charges_difference": round(charge_diff, 2),
                "reason": "; ".join(reasons),
            })
    schema = pa.schema([("entity_id", pa.string()), ("expected", pa.float64()),
                        ("actual", pa.float64()), ("difference", pa.float64()),
                        ("amount_at_risk", pa.decimal128(18, 2)),
                        ("charges_difference", pa.float64()), ("reason", pa.string())])
    return pa.Table.from_pylist(out, schema=schema)
