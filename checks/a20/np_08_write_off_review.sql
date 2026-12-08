-- NP-08 Write-off Review: write-offs need an approval reference and must not exceed the
-- balance written off; recoveries after write-off are listed for the bad-debts-recovered
-- presentation.
-- requires: write_off_register
SELECT w.lan AS entity_id, w.write_off_date, w.write_off_amount AS amount_at_risk, w.approval_ref,
       w.recovery_amount,
       concat_ws('; ',
         CASE WHEN w.approval_ref IS NULL THEN 'no approval reference' END,
         CASE WHEN w.write_off_amount <= 0 THEN 'zero or negative write-off' END,
         CASE WHEN EXISTS (SELECT 1 FROM silver_collection_report c WHERE c.lan = w.lan
                           AND c.receipt_date > w.write_off_date AND c.principal_allocated > 0)
              THEN 'receipt after write-off credited to principal' END) AS reason,
       w._row_no AS source_row_no
FROM silver_write_off_register w
WHERE w.approval_ref IS NULL OR w.write_off_amount <= 0
   OR EXISTS (SELECT 1 FROM silver_collection_report c WHERE c.lan = w.lan
              AND c.receipt_date > w.write_off_date AND c.principal_allocated > 0)
