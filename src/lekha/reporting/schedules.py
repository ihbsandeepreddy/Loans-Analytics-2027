"""RBI and Ind AS schedules for an NBFC limited review, computed from the loaded tapes.

* :func:`iracp_vs_ecl` - the RBI format "Comparison between provisions required under
  IRACP and impairment allowances made under Ind AS 109" (RBI circular on Ind AS
  implementation by NBFCs, 13 March 2020): by RBI asset class and Ind AS stage, gross
  carrying amount, ECL, net carrying amount, IRACP provision and the difference. When the
  IRACP provision is the larger in aggregate, the shortfall goes to an Impairment Reserve.
* :func:`npa_movement` - Gross NPA roll-forward between two tapes (additions, upgrades,
  recoveries, write-offs, other exits), with GNPA %, NNPA % and the provision cover.
* :func:`stage_movement` - the Ind AS 107 reconciliation of gross carrying amount and loss
  allowance by stage (transfers between stages at the opening balance, new loans,
  derecognised loans, write-offs, other movement).
* :func:`disclosures` - Schedule III (Division III) loans by security, concentration of
  advances and of NPAs (top 20 borrowers, top 4 NPA accounts), exposure by product and
  restructured loans.

The RBI asset class is **recomputed** from DPD (not taken from the client's flag) at
borrower level: every loan of a borrower with any loan at 90+ DPD is an NPA. Months as NPA
are counted from the 90th day past due. Rates are in :data:`DEFAULT_RATES` and can be
changed in the engagement settings (``iracp``). Secured portions use the tape's
``covered_amount`` (realisable value of the security), capped at the outstanding.
"""

from __future__ import annotations

from datetime import date
from typing import Any

DEFAULT_RATES: dict[str, float] = {
    "standard_pct": 0.40,
    "substandard_pct": 10.0,
    "d1_secured_pct": 20.0,
    "d2_secured_pct": 30.0,
    "d3_secured_pct": 50.0,
    "doubtful_unsecured_pct": 100.0,
    "loss_pct": 100.0,
}
CLASSES = ("Standard", "Sub-standard", "Doubtful 1", "Doubtful 2", "Doubtful 3", "Loss")

# Days past due at which each class starts: NPA at 90 DPD, Doubtful after 12 months as NPA,
# D2 after a further year, D3 after a further three years.
_CLASS_SQL = """
CASE
    WHEN reported_loss THEN 'Loss'
    WHEN eff_dpd >= 90 + 365 * 5 THEN 'Doubtful 3'
    WHEN eff_dpd >= 90 + 365 * 2 THEN 'Doubtful 2'
    WHEN eff_dpd >= 90 + 365 THEN 'Doubtful 1'
    WHEN eff_dpd >= 90 THEN 'Sub-standard'
    ELSE 'Standard'
END"""


def _d(v: Any) -> str:
    return f"DATE '{v}'"


def tapes_for(con, period_start: date | str | None, as_on: date | str | None) -> tuple:
    """(opening tape, closing tape): the last tape on or before the period start (else the
    first tape) and the last tape on or before the cut-off (else the latest)."""
    tapes = [r[0] for r in con.execute("SELECT tape FROM v_tapes ORDER BY 1").fetchall()]
    if not tapes:
        return None, None
    close = [t for t in tapes if as_on is None or str(t) <= str(as_on)] or tapes
    closing = close[-1]
    before = [t for t in tapes if period_start is not None and str(t) <= str(period_start)]
    opening = before[-1] if before else tapes[0]
    if opening == closing and len(close) > 1:
        opening = close[0]
    return opening, closing


def classify(con, tape, rates: dict | None = None, name: str = "_cls") -> None:
    """Create temp table ``name``: one row per loan on ``tape`` with its RBI class (borrower
    level), Ind AS stage, outstanding, ECL, secured portion and IRACP provision."""
    r = {**DEFAULT_RATES, **(rates or {})}
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE {name} AS
        WITH e AS (
            SELECT lan, customer_id, product_code,
                   coalesce(outstanding_principal, 0) AS pos,
                   coalesce(provision_amount, 0) AS ecl,
                   coalesce(dpd, 0) AS dpd,
                   least(greatest(coalesce(covered_amount, 0), 0),
                         coalesce(outstanding_principal, 0)) AS secured,
                   coalesce(try_cast(regexp_extract(CAST(stage AS VARCHAR), '([123])', 1)
                            AS INTEGER), CASE WHEN coalesce(dpd, 0) >= 90 THEN 3
                                             WHEN coalesce(dpd, 0) > 30 THEN 2 ELSE 1 END)
                       AS stage,
                   upper(coalesce(CAST(asset_class AS VARCHAR), '')) IN ('LOSS', 'L')
                       AS reported_loss,
                   CAST(asset_class AS VARCHAR) AS reported_class,
                   coalesce(npa_flag, FALSE) AS reported_npa,
                   coalesce(restructure_flag, FALSE) AS restructured
            FROM v_ead WHERE tape = {_d(tape)}
        ), b AS (
            SELECT *, max(dpd) OVER (PARTITION BY coalesce(customer_id, lan)) AS borrower_dpd
            FROM e
        ), c AS (
            SELECT *, CASE WHEN dpd < 90 AND borrower_dpd >= 90 THEN 90 ELSE dpd END AS eff_dpd
            FROM b
        )
        SELECT *, {_CLASS_SQL} AS rbi_class,
               {_CLASS_SQL} <> 'Standard' AS npa
        FROM c
        """
    ).fetchall()
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE {name} AS
        SELECT *, round(CASE rbi_class
            WHEN 'Standard' THEN pos * {r["standard_pct"]} / 100
            WHEN 'Sub-standard' THEN pos * {r["substandard_pct"]} / 100
            WHEN 'Doubtful 1' THEN secured * {r["d1_secured_pct"]} / 100
                + (pos - secured) * {r["doubtful_unsecured_pct"]} / 100
            WHEN 'Doubtful 2' THEN secured * {r["d2_secured_pct"]} / 100
                + (pos - secured) * {r["doubtful_unsecured_pct"]} / 100
            WHEN 'Doubtful 3' THEN secured * {r["d3_secured_pct"]} / 100
                + (pos - secured) * {r["doubtful_unsecured_pct"]} / 100
            ELSE pos * {r["loss_pct"]} / 100 END, 2) AS iracp
        FROM {name}
        """
    ).fetchall()


def _rows(con, sql: str) -> list[dict[str, Any]]:
    cur = con.execute(sql)
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]


def _f(v: Any) -> float:
    return float(v or 0)


def iracp_vs_ecl(con, tape, rates: dict | None = None) -> dict[str, Any]:
    """The RBI comparison table for ``tape`` and the Impairment Reserve it implies."""
    classify(con, tape, rates)
    order = ", ".join(f"'{c}'" for c in CLASSES)
    rows = _rows(
        con,
        f"""
        SELECT rbi_class, 'Stage ' || stage AS stage, count(*) AS loans,
               sum(pos) AS gross, sum(ecl) AS ecl, sum(pos) - sum(ecl) AS net,
               sum(iracp) AS iracp, sum(iracp) - sum(ecl) AS difference
        FROM _cls GROUP BY 1, 2
        ORDER BY list_position([{order}], rbi_class), 2
        """,
    )
    for r in rows:
        for k in ("gross", "ecl", "net", "iracp", "difference"):
            r[k] = _f(r[k])
    tot = {
        k: sum(r[k] for r in rows) for k in ("loans", "gross", "ecl", "net", "iracp", "difference")
    }
    npa = [r for r in rows if r["rbi_class"] != "Standard"]
    gnpa = sum(r["gross"] for r in npa)
    ecl_npa = sum(r["ecl"] for r in npa)
    mismatch = _rows(
        con,
        """
        SELECT count(*) AS loans, coalesce(sum(pos), 0) AS pos FROM _cls
        WHERE npa <> reported_npa
        """,
    )[0]
    stage_gap = _rows(
        con,
        """
        SELECT count(*) AS loans, coalesce(sum(pos), 0) AS pos FROM _cls
        WHERE npa AND stage <> 3
        """,
    )[0]
    return {
        "tape": tape,
        "rows": rows,
        "total": tot,
        "impairment_reserve": max(tot["iracp"] - tot["ecl"], 0.0),
        "gnpa": gnpa,
        "gnpa_pct": gnpa * 100 / tot["gross"] if tot["gross"] else None,
        "nnpa": gnpa - ecl_npa,
        "nnpa_pct": (gnpa - ecl_npa) * 100 / (tot["gross"] - ecl_npa)
        if tot["gross"] - ecl_npa
        else None,
        "pcr_pct": ecl_npa * 100 / gnpa if gnpa else None,
        "flag_mismatch": {"loans": mismatch["loans"], "pos": _f(mismatch["pos"])},
        "npa_not_stage3": {"loans": stage_gap["loans"], "pos": _f(stage_gap["pos"])},
        "rates": {**DEFAULT_RATES, **(rates or {})},
    }


def npa_movement(con, opening, closing, rates: dict | None = None) -> dict[str, Any]:
    """Gross NPA roll-forward from ``opening`` to ``closing`` on the recomputed classes."""
    classify(con, opening, rates, "_o")
    classify(con, closing, rates, "_c")
    status = (
        "(SELECT lan, any_value(upper(CAST(loan_status AS VARCHAR))) AS st FROM v_loan GROUP BY 1)"
    )
    r = _rows(
        con,
        f"""
        WITH j AS (
            SELECT o.lan AS olan, c.lan AS clan, coalesce(o.npa, FALSE) AS onpa,
                   coalesce(c.npa, FALSE) AS cnpa, coalesce(o.pos, 0) AS opos,
                   coalesce(c.pos, 0) AS cpos, s.st
            FROM _o o FULL OUTER JOIN _c c ON o.lan = c.lan
            LEFT JOIN {status} s ON s.lan = coalesce(o.lan, c.lan)
        )
        SELECT
            sum(CASE WHEN onpa THEN opos ELSE 0 END) AS opening,
            sum(CASE WHEN cnpa AND NOT onpa THEN cpos ELSE 0 END) AS additions,
            count(*) FILTER (WHERE cnpa AND NOT onpa) AS additions_n,
            sum(CASE WHEN onpa AND clan IS NOT NULL AND NOT cnpa THEN opos ELSE 0 END)
                AS upgrades,
            count(*) FILTER (WHERE onpa AND clan IS NOT NULL AND NOT cnpa) AS upgrades_n,
            sum(CASE WHEN onpa AND cnpa THEN opos - cpos ELSE 0 END) AS recoveries,
            sum(CASE WHEN onpa AND clan IS NULL AND st LIKE '%WRITT%' THEN opos ELSE 0 END)
                AS write_offs,
            count(*) FILTER (WHERE onpa AND clan IS NULL AND st LIKE '%WRITT%') AS write_offs_n,
            sum(CASE WHEN onpa AND clan IS NULL AND st LIKE 'ASSIGN%' THEN opos ELSE 0 END)
                AS sold,
            sum(CASE WHEN onpa AND clan IS NULL AND NOT coalesce(st LIKE '%WRITT%'
                     OR st LIKE 'ASSIGN%', FALSE) THEN opos ELSE 0 END) AS closed,
            sum(CASE WHEN cnpa THEN cpos ELSE 0 END) AS closing,
            sum(CASE WHEN olan IS NOT NULL THEN opos ELSE 0 END) AS opening_book,
            sum(CASE WHEN clan IS NOT NULL THEN cpos ELSE 0 END) AS closing_book
        FROM j
        """,
    )[0]
    out = {k: (_f(v) if not k.endswith("_n") else int(v or 0)) for k, v in r.items()}
    prov = _rows(
        con,
        """
        SELECT (SELECT coalesce(sum(ecl), 0) FROM _o WHERE npa) AS o,
               (SELECT coalesce(sum(ecl), 0) FROM _c WHERE npa) AS c
        """,
    )[0]
    for side, book, p in (
        ("opening", "opening_book", prov["o"]),
        ("closing", "closing_book", prov["c"]),
    ):
        g, b, p = out[side], out[book], _f(p)
        out[f"{side}_gnpa_pct"] = g * 100 / b if b else None
        out[f"{side}_nnpa_pct"] = (g - p) * 100 / (b - p) if b - p else None
        out[f"{side}_pcr_pct"] = p * 100 / g if g else None
        out[f"{side}_provision"] = p
    out["check"] = round(
        out["opening"]
        + out["additions"]
        - out["upgrades"]
        - out["recoveries"]
        - out["write_offs"]
        - out["sold"]
        - out["closed"]
        - out["closing"],
        2,
    )
    out["opening_tape"], out["closing_tape"] = opening, closing
    return out


def stage_movement(con, opening, closing, rates: dict | None = None) -> dict[str, Any]:
    """Ind AS 107 movement of gross carrying amount and ECL by stage."""
    classify(con, opening, rates, "_o")
    classify(con, closing, rates, "_c")
    status = (
        "(SELECT lan, any_value(upper(CAST(loan_status AS VARCHAR))) AS st FROM v_loan GROUP BY 1)"
    )
    rows = _rows(
        con,
        f"""
        SELECT o.stage AS os, c.stage AS cs, coalesce(o.pos, 0) AS opos, coalesce(c.pos, 0) AS cpos,
               coalesce(o.ecl, 0) AS oecl, coalesce(c.ecl, 0) AS cecl,
               coalesce(s.st LIKE '%WRITT%', FALSE) AS wo
        FROM _o o FULL OUTER JOIN _c c ON o.lan = c.lan
        LEFT JOIN {status} s ON s.lan = coalesce(o.lan, c.lan)
        """,
    )
    lines = (
        "Opening balance",
        "Transfer to Stage 1",
        "Transfer to Stage 2",
        "Transfer to Stage 3",
        "New loans originated",
        "Loans derecognised or repaid (other than write-offs)",
        "Write-offs",
        "Net remeasurement and repayments on continuing loans",
        "Closing balance",
    )
    out: dict[str, dict[str, list[float]]] = {
        kind: {ln: [0.0, 0.0, 0.0] for ln in lines} for kind in ("gross", "ecl")
    }
    matrix = [[0.0] * 3 for _ in range(3)]
    for r in rows:
        for kind, o, c in (("gross", r["opos"], r["cpos"]), ("ecl", r["oecl"], r["cecl"])):
            t = out[kind]
            o, c = _f(o), _f(c)
            if r["os"] is not None:
                t["Opening balance"][r["os"] - 1] += o
            if r["cs"] is not None:
                t["Closing balance"][r["cs"] - 1] += c
            if r["os"] is None:
                t["New loans originated"][r["cs"] - 1] += c
            elif r["cs"] is None:
                line = (
                    "Write-offs"
                    if r["wo"]
                    else ("Loans derecognised or repaid (other than write-offs)")
                )
                t[line][r["os"] - 1] -= o
            else:
                if r["os"] != r["cs"]:
                    t[f"Transfer to Stage {r['cs']}"][r["os"] - 1] -= o
                    t[f"Transfer to Stage {r['cs']}"][r["cs"] - 1] += o
                t["Net remeasurement and repayments on continuing loans"][r["cs"] - 1] += c - o
        if r["os"] is not None and r["cs"] is not None:
            matrix[r["os"] - 1][r["cs"] - 1] += _f(r["opos"])
    return {
        "opening_tape": opening,
        "closing_tape": closing,
        "lines": lines,
        "gross": out["gross"],
        "ecl": out["ecl"],
        "transition": matrix,  # opening stage (rows) x closing stage (columns), opening POS
    }


def disclosures(con, tape) -> dict[str, Any]:
    """Schedule III loans by security, concentration and exposure tables for ``tape``."""
    classify(con, tape, None)
    sec = _rows(
        con,
        """
        SELECT CASE WHEN upper(coalesce(CAST(l.security_type AS VARCHAR), '')) IN
                         ('', 'UNSECURED', 'NONE', 'CLEAN') THEN 'Unsecured'
                    ELSE 'Secured by tangible assets' END AS kind,
               count(*) AS loans, sum(c.pos) AS gross, sum(c.ecl) AS ecl
        FROM _cls c LEFT JOIN (SELECT lan, any_value(security_type) AS security_type
                               FROM v_loan GROUP BY 1) l ON l.lan = c.lan
        GROUP BY 1 ORDER BY 1 DESC
        """,
    )
    total = _rows(con, "SELECT sum(pos) AS g, count(*) AS n FROM _cls")[0]
    g = _f(total["g"])
    top20 = _rows(
        con,
        """
        SELECT coalesce(customer_id, lan) AS borrower, count(*) AS loans, sum(pos) AS exposure
        FROM _cls GROUP BY 1 ORDER BY 3 DESC LIMIT 20
        """,
    )
    top4 = _rows(
        con,
        """
        SELECT lan, customer_id AS borrower, rbi_class, pos AS exposure, ecl FROM _cls
        WHERE npa ORDER BY pos DESC LIMIT 4
        """,
    )
    gnpa = _f(_rows(con, "SELECT sum(pos) AS g FROM _cls WHERE npa")[0]["g"])
    product = _rows(
        con,
        """
        SELECT coalesce(product_code, '(blank)') AS product, count(*) AS loans,
               sum(pos) AS gross, sum(pos) FILTER (WHERE npa) AS gnpa, sum(ecl) AS ecl
        FROM _cls GROUP BY 1 ORDER BY 3 DESC
        """,
    )
    for p in product:
        p["gross"], p["gnpa"], p["ecl"] = _f(p["gross"]), _f(p["gnpa"]), _f(p["ecl"])
        p["gnpa_pct"] = p["gnpa"] * 100 / p["gross"] if p["gross"] else None
        p["share_pct"] = p["gross"] * 100 / g if g else None
    restr = _rows(
        con,
        """
        SELECT count(*) AS loans, coalesce(sum(pos), 0) AS gross,
               count(*) FILTER (WHERE npa) AS npa_loans,
               coalesce(sum(pos) FILTER (WHERE npa), 0) AS npa_gross,
               coalesce(sum(ecl), 0) AS ecl
        FROM _cls WHERE restructured
        """,
    )[0]
    for s in sec:
        s["gross"], s["ecl"] = _f(s["gross"]), _f(s["ecl"])
        s["share_pct"] = s["gross"] * 100 / g if g else None
    t20 = sum(_f(x["exposure"]) for x in top20)
    t4 = sum(_f(x["exposure"]) for x in top4)
    return {
        "tape": tape,
        "gross": g,
        "loans": total["n"],
        "security": sec,
        "top20": [dict(x, exposure=_f(x["exposure"])) for x in top20],
        "top20_total": t20,
        "top20_pct": t20 * 100 / g if g else None,
        "top4_npa": [dict(x, exposure=_f(x["exposure"]), ecl=_f(x["ecl"])) for x in top4],
        "top4_total": t4,
        "top4_pct_of_gnpa": t4 * 100 / gnpa if gnpa else None,
        "product": product,
        "restructured": {
            k: (_f(v) if k in ("gross", "npa_gross", "ecl") else v) for k, v in restr.items()
        },  # fmt: skip
    }
