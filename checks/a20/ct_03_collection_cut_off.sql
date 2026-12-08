-- CT-03 Collection Cut-off: receipts dated in the last cutoff_window_days of the period that
-- cleared after the period end (counted in the period but not in the bank), and receipts
-- dated after the period end that cleared before it.
-- requires: collection_report
SELECT receipt_no AS entity_id, 'receipt' AS entity_type, lan, receipt_date, clearing_date, receipt_mode,
       receipt_amount AS amount_at_risk,
       CASE WHEN receipt_date <= {{period_end}} THEN 'cleared after the period end'
            ELSE 'cleared before it was received' END AS reason,
       CASE WHEN receipt_date <= {{period_end}} THEN 'Low' ELSE 'High' END AS severity,
       _row_no AS source_row_no, _load_id AS source_load_id
FROM silver_collection_report
WHERE (receipt_date BETWEEN {{period_end}} - to_days(CAST({{cutoff_window_days}} AS INTEGER)) AND {{period_end}}
       AND clearing_date > {{period_end}})
   OR (receipt_date > {{period_end}} AND clearing_date <= {{period_end}})
