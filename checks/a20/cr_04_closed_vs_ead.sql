-- CR-04 Closed vs EAD: closed LANs still in an EAD on or after their closure date with
-- outstanding, and LANs with zero or negative outstanding in the latest EAD that are not
-- in the Closed Loan List.
-- requires: closed_loan_list, ead
SELECT e.lan AS entity_id, e.tape AS as_on_date, c.closure_date,
       e.outstanding_principal AS amount_at_risk,
       'closed on ' || c.closure_date || ' but outstanding in EAD' AS reason,
       e._row_no AS source_row_no, e._load_id AS source_load_id
FROM v_ead e JOIN silver_closed_loan_list c USING (lan)
WHERE e.tape >= c.closure_date AND e.outstanding_principal > 0
UNION ALL
SELECT e.lan, e.tape, NULL, e.outstanding_principal,
       'zero or negative outstanding but not in the Closed Loan List', e._row_no, e._load_id
FROM v_ead e
WHERE e.tape = {{as_on_date}} AND e.outstanding_principal <= 0
  AND e.lan NOT IN (SELECT lan FROM silver_closed_loan_list WHERE lan IS NOT NULL)
