-- CR-03 Master vs EAD: active loans in the Loan Master that are neither in the latest
-- EAD nor in the Closed Loan List.
-- requires: loan_master, ead
SELECT lan AS entity_id, loan_status, disbursement_date, disbursed_amount,
       'active in Loan Master, not in EAD at ' || {{as_on_date}} || ' and not closed' AS reason,
       _row_no AS source_row_no, _load_id AS source_load_id
FROM v_loan
WHERE loan_status = 'ACTIVE' AND disbursement_date <= {{as_on_date}}
  AND lan NOT IN (SELECT lan FROM v_ead WHERE tape = {{as_on_date}} AND lan IS NOT NULL)
  AND lan NOT IN (SELECT lan FROM silver_closed_loan_list WHERE lan IS NOT NULL)
