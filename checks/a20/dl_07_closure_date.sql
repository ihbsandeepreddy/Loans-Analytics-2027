-- DL-07 Closure Date: closure date on or after disbursement and not after the report
-- date; closed loans need a closure date and active loans must not have one.
-- requires: loan_master
SELECT lan AS entity_id, loan_status, disbursement_date, closure_date,
       concat_ws('; ',
         CASE WHEN loan_status = 'CLOSED' AND closure_date IS NULL THEN 'closed with no closure date' END,
         CASE WHEN loan_status = 'ACTIVE' AND closure_date IS NOT NULL THEN 'active with a closure date' END,
         CASE WHEN closure_date < disbursement_date THEN 'closed before disbursement' END,
         CASE WHEN closure_date > {{period_end}} THEN 'closure after the report date' END) AS reason,
       _row_no AS source_row_no
FROM v_loan
WHERE (loan_status = 'CLOSED' AND closure_date IS NULL)
   OR (loan_status = 'ACTIVE' AND closure_date IS NOT NULL)
   OR closure_date < disbursement_date OR closure_date > {{period_end}}
