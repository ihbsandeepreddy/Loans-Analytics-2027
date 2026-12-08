-- CR-06 Collections to Master: receipts against LANs that are not in the Loan Master.
-- requires: collection_report, loan_master
SELECT lan AS entity_id, receipt_no, receipt_date, receipt_amount AS amount_at_risk,
       'collection against unknown LAN' AS reason, _row_no AS source_row_no,
       _load_id AS source_load_id
FROM silver_collection_report
WHERE lan IS NULL OR lan NOT IN (SELECT lan FROM v_loan)
