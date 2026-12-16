"""Materiality and the draft limited-review observations built from a run's exceptions.

**Materiality** (SA 320 / SRE 2410): overall materiality is a percentage of a benchmark
(gross loans by default, taken from the EAD at the review cut-off, or an amount the auditor
enters for total assets, profit before tax, revenue or a custom basis); performance
materiality is a share of it, and the clearly-trivial threshold a smaller share.

**Draft observations**: one per analytic whose exceptions still matter after review, in the
criteria / condition / effect / recommendation form of an audit observation, ranked by
priority (High: confirmed by the auditor, high-severity exceptions whose exposure reaches
performance materiality, or high-severity fraud, control or regulatory findings, which are
material by nature). Exceptions dispositioned *Explained, no misstatement* drop out;
Low-only listings
(working-paper tables) are left out unless the auditor marked one a misstatement or control
deficiency. The auditor edits the text before it goes anywhere: these are drafts.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from lekha.reporting.insights import finding_text
from lekha.reporting.results import RunData
from lekha.schemas import Disposition
from lekha.storage import Engagement

BENCHMARKS = {
    "gross_loans": "Gross loans (EAD principal at the cut-off)",
    "total_assets": "Total assets",
    "pbt": "Profit before tax",
    "revenue": "Total revenue",
    "custom": "Custom basis",
}

#: Criteria (what should be) and recommendation by analytic group code.
CRITERIA: dict[str, tuple[str, str]] = {
    "DCI": (
        "SA 500 requires information produced by the entity to be complete and accurate; RBI "
        "Master Direction on IT Governance (2023) requires data integrity controls over core "
        "systems.",
        "Correct the source records, add input validations in the loan system and reconcile "
        "system reports before they are used for financial reporting.",
    ),
    "CR": (
        "Every loan in the general ledger should appear in each loan report and vice versa "
        "(completeness assertion, SA 500/SA 520).",
        "Investigate the missing records, correct the report extraction logic and add a "
        "monthly report-to-GL reconciliation with sign-off.",
    ),
    "DL": (
        "Loan events must occur in a valid order and on valid dates (occurrence assertion; "
        "Ind AS 109 recognition on disbursement).",
        "Correct the dates in the system and add date-sequence validations at data entry.",
    ),
    "AC": (
        "Loan terms booked must agree to the sanction letter and Key Fact Statement (RBI Fair"
        " Practices Code and KFS directions).",
        "Correct the terms, refund any excess charged and enforce system controls against the"
        " sanction.",
    ),
    "RR": (
        "The loan book must roll forward (opening + disbursed - collected - written off = "
        "closing) and agree to the general ledger.",
        "Reconcile the differences, pass correcting entries where needed and make the roll-"
        "forward a monthly closing control.",
    ),
    "II": (
        "Interest income is recognised on the effective interest method (Ind AS 109 B5.4) and"
        " not on NPAs beyond what the IRACP norms permit.",
        "Recompute the income for the affected loans, pass adjusting entries and review the "
        "accrual logic.",
    ),
    "NP": (
        "RBI Scale Based Regulation IRACP norms: NPA at over 90 DPD, at borrower level, "
        "upgraded only when all arrears are paid; Ind AS 109 staging consistent with them.",
        "Reclassify the accounts, recompute provisions and fix the classification logic in "
        "the system.",
    ),
    "CL": (
        "Collections must be complete and appropriated correctly; charges must follow the "
        "approved schedule; documents released within 30 days of closure (RBI, September "
        "2023).",
        "Correct the appropriation, refund wrong charges and monitor closure turnaround.",
    ),
    "BR": (
        "Funds must reach the borrower or the dealer after KYC (RBI KYC Master Direction "
        "2016); lending to related parties needs approval (RBI SBR Directions).",
        "Verify the beneficiaries and borrowers, report confirmed frauds and strengthen "
        "disbursement checks.",
    ),
    "CT": (
        "Transactions must be recorded in the correct period (cut-off); unusual trends need "
        "explanation (SA 520).",
        "Correct the cut-off, obtain explanations for unusual movements and review period-end"
        " entries.",
    ),
    "PB": (
        "Ind AS 109 ECL assumptions must be supported by the portfolio's observed behaviour.",
        "Update the ECL assumptions for the cohorts and segments behaving differently and "
        "document the review.",
    ),
    "EC": (
        "Ind AS 109 Section 5.5: 12-month ECL for Stage 1, lifetime ECL after a significant "
        "increase in credit risk, probability-weighted forward-looking scenarios, back-tested"
        " parameters.",
        "Recompute ECL for the affected loans, correct staging and recalibrate or back-test "
        "the model; document management overlays and their approval.",
    ),
    "EI": (
        "Ind AS 109 effective interest method: fees and costs integral to the loan are "
        "amortised over its life (B5.4.1-3), released on closure, and Stage 3 income is on "
        "the net carrying amount.",
        "Correct the EIR schedules, release unamortised balances on closed loans and agree "
        "EIR balances to the general ledger every month.",
    ),
    "DT": (
        "Ind AS 109 derecognition (3.2.6) and the RBI Transfer of Loan Exposures Directions "
        "2021 (minimum holding period, MRR, no credit enhancement on direct assignment); co-"
        "lending model 2020.",
        "Reassess derecognition, correct the accounting for transfers and remit investors' "
        "share on time.",
    ),
    "SA": (
        "SA 520: recorded amounts must fall within the auditor's independent expectation, or "
        "the difference is investigated.",
        "Obtain and corroborate management's explanation of the differences; correct any "
        "misstatement.",
    ),
    "FN": (
        "SA 240: the auditor responds to fraud risk indicators; RBI Master Directions on "
        "Fraud Risk Management in NBFCs (2024) require early-warning signals and reporting of"
        " frauds.",
        "Investigate each indicator, report confirmed frauds to the Board and RBI within the "
        "timelines and strengthen onboarding and disbursement controls.",
    ),
    "IP": (
        "Internal financial controls (Companies Act 2013 s.143(3)(i)): segregation of duties,"
        " delegation of powers and a controlled loan process.",
        "Remove conflicting access, disable exited users, enforce the authority matrix in the"
        " system and review exceptions monthly.",
    ),
    "RE": (
        "Recovery under the Fair Practices Code, SARFAESI and the Limitation Act 1963; "
        "repossessed assets sold at fair value.",
        "Act on overdue legal cases, obtain acknowledgements before limitation and review "
        "repossession sales.",
    ),
    "RG": (
        "RBI Scale Based Regulation and related directions: SMA/CRILC and CIC reporting, ALM "
        "and liquidity, microfinance limits (2022), digital lending DLG cap (2023), pricing "
        "policy.",
        "Correct the regulatory returns and bureau submissions, and add pre-submission "
        "reconciliations.",
    ),
    "DS": (
        "Ind AS 107 and Schedule III Division III presentation and RBI disclosure "
        "requirements must agree to the books; SA 530 sampling.",
        "Agree the notes and RBI disclosures to these recomputations and correct differences "
        "before the results are published.",
    ),
}

_NOUN = {
    "lan": "loans",
    "customer": "customers",
    "user": "users",
    "transaction": "transactions",
    "segment": "segments",
    "cohort": "cohorts",
    "pool": "pools",
    "portfolio": "portfolio lines",
    "gl_account": "GL accounts",
    "return_line": "return lines",
    "application": "applications",
    "dealer": "dealers",
    "agent": "agents",
    "branch": "branches",
    "customer_group": "borrower groups",
    "scenario": "scenarios",
}
_EFFECT = {
    "FN": "Risk of fraud and of loans that do not exist or will not be repaid",
    "IP": "Weak internal financial controls over lending and accounting",
    "RG": "Regulatory non-compliance and misreporting to RBI or credit bureaus",
    "EC": "Possible misstatement of the ECL allowance",
    "EI": "Possible misstatement of interest and fee income under the EIR method",
    "NP": "Possible misstatement of NPAs and provisions",
    "DS": "Misstated notes or RBI disclosures",
    "DT": "Possible wrong derecognition or regulatory breach on transferred loans",
}
_QUALITATIVE = {"FN", "IP", "BR", "RG"}
_DROP = {Disposition.EXPLAINED.value}
_MARKED = {Disposition.MISSTATEMENT.value, Disposition.CONTROL.value}


def gross_loans(e: Engagement, as_on: date | str | None = None) -> float | None:
    """Principal outstanding on the last EAD tape on or before ``as_on`` (default: latest)."""
    from lekha.reporting import portfolio

    try:
        con = portfolio.connect(e, refresh=False)
    except Exception:  # noqa: BLE001 - no catalog yet
        return None
    try:
        upto = f"WHERE tape <= DATE '{as_on}'" if as_on else ""
        where = f"tape = (SELECT max(tape) FROM v_ead {upto})"
        row = con.execute(f"SELECT sum(outstanding_principal) FROM v_ead WHERE {where}").fetchall()
        return float(row[0][0]) if row and row[0][0] is not None else None
    except Exception:  # noqa: BLE001 - EAD not loaded
        return None
    finally:
        con.close()


def materiality(e: Engagement, st: dict, as_on: date | str | None = None) -> dict[str, Any]:
    """Overall, performance and clearly-trivial amounts from the engagement's settings."""
    m = st.get("materiality") or {}
    basis = m.get("benchmark") or "gross_loans"
    amount = m.get("benchmark_amount")
    source = "entered"
    if basis == "gross_loans" and amount in (None, "", 0):
        amount = gross_loans(e, as_on)
        source = "EAD at the cut-off"
    amount = float(amount) if amount not in (None, "") else None
    om = round(amount * float(m.get("overall_pct", 1.0)) / 100, 2) if amount else None
    pm = round(om * float(m.get("performance_pct", 75.0)) / 100, 2) if om else None
    ct = round(om * float(m.get("trivial_pct", 5.0)) / 100, 2) if om else None
    return {
        "benchmark": basis,
        "benchmark_label": BENCHMARKS.get(basis, basis),
        "benchmark_amount": amount,
        "benchmark_source": source if amount else "not available",
        "overall_pct": float(m.get("overall_pct", 1.0)),
        "performance_pct": float(m.get("performance_pct", 75.0)),
        "trivial_pct": float(m.get("trivial_pct", 5.0)),
        "overall": om,
        "performance": pm,
        "trivial": ct,
        "rationale": m.get("rationale") or "",
    }


def _num(v: Any) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _inr(v: float | None) -> str:
    if v is None:
        return "-"
    a = abs(v)
    if a >= 1e7:
        s = f"₹{a / 1e7:,.2f} crore"
    elif a >= 1e5:
        s = f"₹{a / 1e5:,.2f} lakh"
    else:
        s = f"₹{a:,.0f}"
    return ("-" if v < 0 else "") + s


def draft(
    run: RunData, mat: dict[str, Any] | None = None, examples: int = 3
) -> list[dict[str, Any]]:
    """Draft observations for ``run``, highest priority first."""
    mat = mat or {}
    pm, ct = mat.get("performance"), mat.get("trivial")
    by_ref: dict[str, list[dict]] = {}
    for r in run.exceptions.to_pylist():
        if r.get("status") in _DROP:
            continue
        by_ref.setdefault(r["check_ref"], []).append(r)
    out = []
    for ref, rows in by_ref.items():
        spec = run.specs.get(ref)
        if spec is None:
            continue
        marked = [r for r in rows if r.get("status") in _MARKED]
        sig = [r for r in rows if r.get("severity") in ("High", "Medium")]
        if not sig and not marked:
            continue  # a Low-only listing (working-paper table)
        high = sum(1 for r in rows if r.get("severity") == "High")
        med = sum(1 for r in rows if r.get("severity") == "Medium")
        # Exposure on the items that drive the priority: confirmed ones, else High, else all.
        drivers = marked or [r for r in sig if r.get("severity") == "High"] or sig
        amt = sum(_num(r.get("amount_at_risk")) for r in drivers)
        entities = len({r["entity_id"] for r in sig or marked})
        kinds = {r.get("entity_type") or "item" for r in sig or marked}
        noun = _NOUN.get(kinds.pop(), "items") if len(kinds) == 1 else "items"
        if ct and amt and amt < ct and not high and not marked:
            continue  # clearly trivial
        code = spec.raw.get("group_code") or ref.split("-")[0]
        # Fraud, control and regulatory findings are material by nature (SA 320 para A2,
        # SA 240), whatever the amount.
        if marked or (high and ((pm and amt >= pm) or code in _QUALITATIVE)):
            priority = "High"
        elif high or (pm and amt >= pm):
            priority = "Medium"
        else:
            priority = "Low"
        crit, rec = CRITERIA.get(code, ("", "Investigate and correct the exceptions."))
        ex = sorted(
            sig or marked,
            key=lambda r: (r.get("severity") != "High", -_num(r.get("amount_at_risk"))),
        )
        lines = []
        for r in ex[:examples]:
            reason = None
            if r.get("details"):
                try:
                    reason = json.loads(r["details"]).get("reason")
                except (ValueError, AttributeError):
                    reason = None
            text = finding_text(reason, r.get("expected"), r.get("actual"), None)
            lines.append(f"{r['entity_id']}: {text}".strip())
        cond = (
            f"{len(sig or marked)} exception(s) on {entities} {noun} ({high} high, {med} medium);"
            f" exposure on the {'confirmed' if marked else 'high' if high else 'flagged'} items"
            f" {_inr(amt)}."
        )
        if marked:
            cond += (
                f" {len(marked)} confirmed by the auditor as misstatement or control deficiency."
            )
        effect = _EFFECT.get(code, "Possible misstatement of the loan book, income or provisions")
        if pm:
            share = f"{amt * 100 / pm:,.0f}%"
            effect += f"; the exposure is {share} of performance materiality ({_inr(pm)})"
        out.append(
            {
                "ref": ref,
                "area": spec.group,
                "title": spec.title,
                "priority": priority,
                "criteria": crit,
                "condition": cond,
                "examples": lines,
                "cause": "",
                "effect": effect + ".",
                "recommendation": rec,
                "management_response": "",
                "exceptions": len(sig or marked),
                "high": high,
                "amount_at_risk": round(amt, 2),
                "above_performance_materiality": bool(pm and amt >= pm),
                "confirmed": len(marked),
            }
        )
    order = {"High": 0, "Medium": 1, "Low": 2}
    out.sort(key=lambda o: (order[o["priority"]], -o["high"], -o["amount_at_risk"], o["ref"]))
    for i, o in enumerate(out, 1):
        o["no"] = i
    return out
