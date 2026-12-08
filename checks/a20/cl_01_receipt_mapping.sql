-- CL-01 Receipt Mapping: receipts against a LAN that is not in the Loan Master, receipts
-- (partly) parked in suspense, and receipts dated after the loan's closure.
-- requires: collection_report, loan_master
SELECT c.receipt_no AS entity_id, 'receipt' AS entity_type, c.lan, c.receipt_date,
       c.receipt_amount, c.suspense_amount,
       coalesce(c.suspense_amount, c.receipt_amount) AS amount_at_risk,
       CASE WHEN l.lan IS NULL THEN 'LAN not in the Loan Master'
            WHEN coalesce(c.suspense_amount, 0) > 0 THEN 'receipt held in suspense'
            ELSE 'receipt after the loan closed' END AS reason,
       CASE WHEN l.lan IS NULL OR coalesce(c.suspense_amount, 0) > 0 THEN 'High' ELSE 'Medium' END AS severity,
       c._row_no AS source_row_no, c._load_id AS source_load_id
FROM silver_collection_report c
LEFT JOIN v_loan l ON l.lan = c.lan
LEFT JOIN silver_closed_loan_list x ON x.lan = c.lan
WHERE l.lan IS NULL OR coalesce(c.suspense_amount, 0) > 0
   OR (x.closure_date IS NOT NULL AND c.receipt_date > x.closure_date)
