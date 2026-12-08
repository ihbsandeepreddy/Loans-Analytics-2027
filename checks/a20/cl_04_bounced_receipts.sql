-- CL-04 Bounced Receipts: bounced or reversed receipts. No reversal date (the receipt still
-- reduces the balance) is High; a reversal posted in a later month than the bounce is Medium.
-- requires: collection_report
SELECT receipt_no AS entity_id, 'receipt' AS entity_type, lan, receipt_date, receipt_status,
       reversal_date, receipt_amount AS amount_at_risk,
       CASE WHEN reversal_date IS NULL THEN 'bounced receipt not reversed'
            ELSE 'reversal posted in a later month' END AS reason,
       CASE WHEN reversal_date IS NULL THEN 'High' ELSE 'Medium' END AS severity,
       _row_no AS source_row_no, _load_id AS source_load_id
FROM silver_collection_report
WHERE upper(receipt_status) IN ('BOUNCED', 'REVERSED', 'RETURNED', 'DISHONOURED')
  AND (reversal_date IS NULL OR date_trunc('month', reversal_date) > date_trunc('month', receipt_date))
