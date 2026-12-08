-- RR-07 Accrued Interest: accrued-but-not-due interest on the schedule method (the
-- convention II-01 allows): the next instalment's interest x days from the last due date
-- (or disbursement) to the tape / days in that instalment period. Simple
-- outstanding x ROI x days / 365 differs on clean books (principal drops on the due date,
-- broken first periods), so it is not used. NPA loans accrue nothing.
-- requires: ead, repayment_schedule, loan_master
-- param tolerance_abs = 1
WITH s AS (
  SELECT s.lan, s.due_date, s.interest_due,
         coalesce(lag(s.due_date) OVER (PARTITION BY s.lan ORDER BY s.instalment_no),
                  l.interest_start_date, l.disbursement_date) AS prev_due
  FROM silver_repayment_schedule s JOIN v_loan l USING (lan)),
x AS (
  SELECT e.lan, e.tape, e.accrued_not_due_interest, e.outstanding_principal, e.roi_pct, e._row_no,
         CASE WHEN e.npa_flag THEN 0
              ELSE coalesce(round(s.interest_due * days(s.prev_due, e.tape) / days(s.prev_due, s.due_date), 2), 0) END AS expected,
         round(e.outstanding_principal * e.roi_pct / 100 * days(s.prev_due, e.tape) / {{day_count_basis}}, 2) AS simple_method
  FROM v_ead e LEFT JOIN s ON s.lan = e.lan AND s.prev_due <= e.tape AND s.due_date > e.tape)
SELECT lan AS entity_id, tape AS as_on_date, expected, accrued_not_due_interest AS actual,
       accrued_not_due_interest - expected AS difference, simple_method,
       outstanding_principal AS amount_at_risk, _row_no AS source_row_no
FROM x WHERE abs(coalesce(accrued_not_due_interest, 0) - expected) > {{tolerance_abs}}
