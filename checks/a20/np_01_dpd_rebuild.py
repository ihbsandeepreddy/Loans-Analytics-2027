"""NP-01 DPD Rebuild.

Rebuild DPD at each tape from the repayment schedule and the principal repaid: principal
repaid = disbursed - outstanding principal; the oldest unpaid instalment is the first
whose cumulative scheduled principal exceeds it (receipts go to interest before principal
within an instalment, so a part-paid principal means that instalment is still unpaid).
DPD = tape - its due date when due, else 0. Compared with the EAD's DPD.
"""

REQUIRES = ["ead", "repayment_schedule"]
PARAMS = {"tolerance_abs": 1.0, "tolerance_days": 0}


def run(ctx):
    return """
    WITH s AS (
      SELECT lan, instalment_no, due_date,
             sum(principal_due) OVER (PARTITION BY lan ORDER BY instalment_no) AS cum_principal
      FROM silver_repayment_schedule),
    e AS (SELECT lan, tape, dpd, stage, npa_flag, outstanding_principal, disbursed_amount, _row_no,
                 disbursed_amount - outstanding_principal AS principal_repaid FROM v_ead
          WHERE outstanding_principal > 0),
    u AS (
      SELECT e.lan, e.tape, min(s.due_date) AS oldest_unpaid_due
      FROM e JOIN s ON s.lan = e.lan AND s.cum_principal > e.principal_repaid + {{tolerance_abs}}
      GROUP BY e.lan, e.tape)
    SELECT e.lan AS entity_id, e.tape AS as_on_date,
           CASE WHEN u.oldest_unpaid_due <= e.tape THEN days(u.oldest_unpaid_due, e.tape) ELSE 0 END AS expected,
           e.dpd AS actual,
           e.dpd - CASE WHEN u.oldest_unpaid_due <= e.tape THEN days(u.oldest_unpaid_due, e.tape) ELSE 0 END AS difference,
           u.oldest_unpaid_due, e.stage, e.npa_flag, e.outstanding_principal AS amount_at_risk,
           e._row_no AS source_row_no
    FROM e JOIN u USING (lan, tape)
    WHERE abs(e.dpd - CASE WHEN u.oldest_unpaid_due <= e.tape THEN days(u.oldest_unpaid_due, e.tape) ELSE 0 END)
          > {{tolerance_days}}
    """
