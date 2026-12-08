-- DL-09 Receipt Dates: receipts dated before disbursement or after closure.
-- requires: collection_report, loan_master
SELECT c.receipt_no AS entity_id, c.lan, c.receipt_date, l.disbursement_date,
       coalesce(l.closure_date, cl.closure_date) AS closure_date,
       c.receipt_amount AS amount_at_risk,
       CASE WHEN c.receipt_date < l.disbursement_date THEN 'receipt before disbursement'
            ELSE 'receipt after closure' END AS reason,
       c._row_no AS source_row_no
FROM silver_collection_report c JOIN v_loan l USING (lan)
LEFT JOIN silver_closed_loan_list cl USING (lan)
WHERE c.receipt_date < l.disbursement_date
   OR c.receipt_date > coalesce(l.closure_date, cl.closure_date)
