-- CR-01 Disbursement to EAD: LANs in the period's Disbursement Report missing from the
-- latest EAD, after clearing those closed, written off or assigned.
-- requires: disbursement_report, ead
WITH gone AS (
  SELECT lan FROM silver_closed_loan_list WHERE lan IS NOT NULL
  UNION SELECT lan FROM silver_write_off_register WHERE lan IS NOT NULL
  UNION SELECT lan FROM silver_assignment_register WHERE lan IS NOT NULL
  UNION SELECT lan FROM v_loan WHERE assignment_flag OR loan_status IN ('CLOSED', 'WRITTEN_OFF', 'ASSIGNED'))
SELECT d.lan AS entity_id, min(d.disbursement_date) AS disbursement_date,
       sum(d.disbursed_amount) AS amount_at_risk,
       'disbursed but not in the EAD at ' || {{as_on_date}} AS reason,
       min(d._row_no) AS source_row_no
FROM silver_disbursement_report d
WHERE d.lan NOT IN (SELECT lan FROM v_ead WHERE tape = {{as_on_date}} AND lan IS NOT NULL)
  AND d.lan NOT IN (SELECT lan FROM gone)
  AND d.disbursement_date <= {{as_on_date}}
GROUP BY d.lan
