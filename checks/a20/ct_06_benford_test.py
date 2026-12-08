"""CT-06 Benford Test.

First-digit test (Benford's Law) on disbursed and EMI amounts, and a round-number test.
Conformity is judged by the mean absolute deviation (Nigrini): above mad_threshold the
field does not conform, and each first digit whose z-statistic exceeds z_threshold is
listed. Amounts that are exact multiples of round_unit beyond round_share_pct of the field
are listed as one finding. Results are at portfolio level (entity ``field|digit``).
"""

import math

import pyarrow as pa

REQUIRES = ["loan_master"]
PARAMS = {"mad_threshold": 0.015, "z_threshold": 2.57, "round_unit": 1000, "round_share_pct": 60, "min_n": 300}
FIELDS = ("disbursed_amount", "emi_amount")


def run(ctx):
    v = ctx.values()
    rows = []
    for f in FIELDS:
        t = ctx.query(
            f"""SELECT CAST(substr(regexp_replace(CAST(CAST(abs({f}) AS DECIMAL(18,2)) AS VARCHAR), '[^1-9]*', '', ''), 1, 1)
                            AS INTEGER) AS d,
                       count(*) AS n, CAST(sum(abs({f})) AS DOUBLE) AS amt,
                       count(*) FILTER (WHERE {f} % {v["round_unit"]} = 0) AS rnd
                FROM v_loan WHERE {f} IS NOT NULL AND {f} <> 0 GROUP BY 1"""
        ).to_pylist()
        n = sum(r["n"] for r in t if r["d"])
        if n < v["min_n"]:
            continue
        obs = {r["d"]: r for r in t if r["d"]}
        mad = 0.0
        stats = []
        for d in range(1, 10):
            p = math.log10(1 + 1 / d)
            o = obs.get(d, {"n": 0, "amt": 0})["n"] / n
            mad += abs(o - p) / 9
            z = (abs(o - p) - 1 / (2 * n)) / math.sqrt(p * (1 - p) / n)
            stats.append((d, p, o, z, obs.get(d, {"amt": 0})["amt"]))
        if mad > v["mad_threshold"]:
            for d, p, o, z, amt in stats:
                if z > v["z_threshold"]:
                    rows.append({
                        "entity_id": f"{f}|{d}", "entity_type": "portfolio", "field": f, "digit": d,
                        "expected": round(p * 100, 2), "actual": round(o * 100, 2), "difference": round((o - p) * 100, 2),
                        "z_stat": round(z, 2), "mad": round(mad, 4), "amount_at_risk": amt,
                        "reason": "first-digit frequency departs from Benford", "severity": "Medium",
                    })
        rnd = sum(r["rnd"] for r in t)
        if rnd / n * 100 > v["round_share_pct"]:
            rows.append({
                "entity_id": f"{f}|round", "entity_type": "portfolio", "field": f, "digit": None,
                "expected": v["round_share_pct"], "actual": round(rnd / n * 100, 2), "difference": None,
                "z_stat": None, "mad": round(mad, 4), "amount_at_risk": None,
                "reason": f"amounts that are multiples of {v['round_unit']} are unusually common", "severity": "Low",
            })
    schema = pa.schema([("entity_id", pa.string()), ("entity_type", pa.string()), ("field", pa.string()),
                        ("digit", pa.int32()), ("expected", pa.float64()), ("actual", pa.float64()),
                        ("difference", pa.float64()), ("z_stat", pa.float64()), ("mad", pa.float64()),
                        ("amount_at_risk", pa.float64()), ("reason", pa.string()), ("severity", pa.string())])
    return pa.Table.from_pylist(rows, schema=schema)
