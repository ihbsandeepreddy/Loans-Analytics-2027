-- NP-03 Upgrade Testing: an NPA may be upgraded only when all arrears are paid. Flags an
-- upgrade date while the loan is still NPA or overdue at the tape, and an upgrade date with
-- no receipt on that date (the receipt that cleared the arrears).
-- requires: npa_report, collection_report
SELECT n.lan AS entity_id, n.tape AS as_on_date, n.upgrade_date, n.npa_flag, n.dpd, n.overdue_amount,
       n.outstanding_principal AS amount_at_risk,
       concat_ws('; ',
         CASE WHEN n.npa_flag THEN 'upgrade recorded while still NPA' END,
         CASE WHEN n.dpd > 90 THEN 'DPD above 90 at the tape' END,
         CASE WHEN NOT EXISTS (SELECT 1 FROM silver_collection_report c WHERE c.lan = n.lan
                               AND c.receipt_date = n.upgrade_date) THEN 'no receipt on the upgrade date' END) AS reason,
       n._row_no AS source_row_no
FROM v_npa n
WHERE n.upgrade_date IS NOT NULL
  AND n.upgrade_date > last_day(n.tape - INTERVAL 1 MONTH) AND n.upgrade_date <= n.tape
  AND (n.npa_flag OR n.dpd > 90
       OR NOT EXISTS (SELECT 1 FROM silver_collection_report c WHERE c.lan = n.lan AND c.receipt_date = n.upgrade_date))
