-- RR-02 Disbursement Reconciliation: each month's disbursements must be added to that
-- month's EAD and stay in every later tape. Lists disbursed LANs missing from a tape on
-- or after their disbursement month (unless closed, written off or assigned by then).
-- requires: disbursement_report, ead
WITH t AS (SELECT tape, last_day(tape - INTERVAL 1 MONTH) AS m0 FROM v_tapes),
d AS (
  SELECT d.lan, t.tape, sum(d.disbursed_amount) FILTER (WHERE coalesce(d.tranche_no, 1) = 1) AS disbursed
  FROM silver_disbursement_report d JOIN t ON d.disbursement_date <= t.tape
  WHERE d.disbursement_date >= {{period_start}}
  GROUP BY d.lan, t.tape),
gone AS (
  SELECT lan, closure_date AS d FROM silver_closed_loan_list
  UNION ALL SELECT lan, write_off_date FROM silver_write_off_register
  UNION ALL SELECT lan, assignment_date FROM silver_assignment_register)
SELECT d.lan AS entity_id, d.tape AS as_on_date, d.disbursed AS amount_at_risk,
       'disbursed, not in the EAD at ' || d.tape AS reason
FROM d
WHERE NOT EXISTS (SELECT 1 FROM v_ead e WHERE e.lan = d.lan AND e.tape = d.tape)
  AND NOT EXISTS (SELECT 1 FROM gone g WHERE g.lan = d.lan AND g.d <= d.tape)
