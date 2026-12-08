"""II-01 Interest Recompute (schedule method).

Contractual interest per LAN per month on the schedule method that II-01 allows: for
every instalment period (previous due date, or the interest start date for the first,
to the due date) overlapping the month, instalment interest x overlapping days / days in
the period. A simple opening principal x ROI x days / 365 differs from it by more than
10% on many clean loan-months (principal falls on the due date, broken first periods),
so it is only shown for reference.

Rows outside the method are left to other checks: NPA months and the month of an upgrade
(income on receipt, NP-06), and the month a loan closes (II-03 / II-04).
"""

REQUIRES = ["interest_file", "repayment_schedule", "loan_master", "ead"]
PARAMS = {"tolerance_abs": 1.0, "day_count_basis": 365}


def run(ctx):
    return """
    WITH s AS (
      SELECT s.lan, s.due_date, s.interest_due,
             coalesce(lag(s.due_date) OVER (PARTITION BY s.lan ORDER BY s.instalment_no),
                      l.interest_start_date, l.disbursement_date) AS prev_due
      FROM silver_repayment_schedule s JOIN v_loan l USING (lan)),
    e AS (SELECT lan, tape, npa_flag, lag(npa_flag) OVER (PARTITION BY lan ORDER BY tape) AS prev_npa
          FROM v_ead),
    i AS (
      SELECT i.*, last_day(i.tape - INTERVAL 1 MONTH) AS m0
      FROM v_int i JOIN e USING (lan, tape)
      WHERE NOT coalesce(e.npa_flag, FALSE) AND NOT coalesce(e.prev_npa, FALSE)
        AND NOT EXISTS (SELECT 1 FROM v_npa u WHERE u.lan = i.lan AND u.upgrade_date > last_day(i.tape - INTERVAL 1 MONTH)
                        AND u.upgrade_date <= i.tape)
        AND i.lan NOT IN (SELECT lan FROM silver_closed_loan_list
                          WHERE closure_date <= i.tape AND lan IS NOT NULL)),
    x AS (
      SELECT i.lan, i.tape, i.interest_income, i.opening_principal, i.roi_pct, i.accrual_days, i._row_no,
             coalesce(sum(s.interest_due * days(greatest(s.prev_due, i.m0), least(s.due_date, i.tape))
                          / days(s.prev_due, s.due_date)), 0) AS expected
      FROM i LEFT JOIN s ON s.lan = i.lan AND s.due_date > i.m0 AND s.prev_due < i.tape
      GROUP BY ALL)
    SELECT lan AS entity_id, tape AS as_on_date, round(expected, 2) AS expected,
           interest_income AS actual, interest_income - round(expected, 2) AS difference,
           round(opening_principal * roi_pct / 100 * accrual_days / {{day_count_basis}}, 2) AS simple_method,
           opening_principal AS amount_at_risk, _row_no AS source_row_no
    FROM x WHERE abs(interest_income - expected) > {{tolerance_abs}}
    """
