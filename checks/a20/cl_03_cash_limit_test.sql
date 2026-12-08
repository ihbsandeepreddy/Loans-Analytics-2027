-- CL-03 Cash Limit Test: cash received from one customer on one day of cash_limit_inr or
-- more (Income-tax Act s.269ST) is High. With near_limit_band_pct set, days within that
-- band below the limit are listed as Low (structuring pattern).
-- requires: collection_report
-- param near_limit_band_pct = 0
WITH d AS (
  SELECT coalesce(customer_id, lan) AS customer_id, receipt_date, sum(receipt_amount) AS cash_total,
         count(*) AS receipts, string_agg(receipt_no, ', ' ORDER BY receipt_no) AS receipt_nos,
         string_agg(DISTINCT lan, ', ') AS lans
  FROM silver_collection_report
  WHERE upper(receipt_mode) = 'CASH' AND coalesce(receipt_status, 'CLEARED') NOT IN ('BOUNCED', 'REVERSED')
  GROUP BY ALL)
SELECT customer_id || '|' || CAST(receipt_date AS VARCHAR) AS entity_id, 'customer_day' AS entity_type,
       customer_id, receipt_date, receipts, receipt_nos, lans,
       {{cash_limit_inr}} AS expected, cash_total AS actual, cash_total AS amount_at_risk,
       CASE WHEN cash_total >= {{cash_limit_inr}} THEN 'cash at or above the s.269ST limit'
            ELSE 'cash just below the limit' END AS reason,
       CASE WHEN cash_total >= {{cash_limit_inr}} THEN 'High' ELSE 'Low' END AS severity
FROM d
WHERE cash_total >= {{cash_limit_inr}}
   OR (coalesce({{near_limit_band_pct}}, 0) > 0
       AND cash_total >= {{cash_limit_inr}} * (1 - coalesce({{near_limit_band_pct}}, 0) / 100))
