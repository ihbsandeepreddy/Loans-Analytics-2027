-- CL-09 Advance Receipts: advance receipts not adjusted against an EMI within adjust_days of
-- receipt (or by the period end), and adjustments dated before the receipt.
-- requires: collection_report
-- param adjust_days = 35
SELECT receipt_no AS entity_id, 'receipt' AS entity_type, lan, receipt_date, advance_receipt_amount,
       advance_adjusted_date, advance_receipt_amount AS amount_at_risk,
       CASE WHEN advance_adjusted_date < receipt_date THEN 'adjusted before it was received'
            WHEN advance_adjusted_date IS NULL THEN 'advance not adjusted'
            ELSE 'advance adjusted late' END AS reason,
       CASE WHEN advance_adjusted_date < receipt_date THEN 'High' ELSE 'Medium' END AS severity,
       _row_no AS source_row_no, _load_id AS source_load_id
FROM silver_collection_report
WHERE coalesce(advance_receipt_amount, 0) > 0
  AND (advance_adjusted_date < receipt_date
       OR days(receipt_date, coalesce(advance_adjusted_date, {{period_end}})) > {{adjust_days}})
