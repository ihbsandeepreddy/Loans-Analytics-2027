-- CL-08 Prepayments: foreclosure charges against policy (foreclosure_charge_pct of the
-- principal foreclosed; none on floating-rate loans to individuals for non-business
-- purposes), prepayment charges on such barred loans, and part-prepayments with no EMI or
-- tenure change recorded in the change log within recast_days.
-- requires: closed_loan_list, loan_master, collection_report
-- param foreclosure_charge_pct = {'FIXED': 4.0, 'FLOATING': 2.0}
-- param tolerance_abs = 1
-- param estimate_tolerance_pct = 0.25
-- param recast_days = 45
WITH l AS (
  SELECT lan, rate_type, borrower_type, loan_purpose,
         (rate_type = 'FLOATING' AND upper(coalesce(borrower_type, '')) = 'INDIVIDUAL'
          AND upper(coalesce(loan_purpose, '')) <> 'BUSINESS') AS barred
  FROM v_loan),
r AS (
  SELECT lan, sum(principal_allocated) AS principal, sum(foreclosure_charge_amount) AS fc_collected
  FROM silver_collection_report WHERE coalesce(foreclosure_charge_amount, 0) > 0 GROUP BY lan),
fc AS (
  SELECT c.lan, c.closure_date AS event_date, c.outstanding_at_closure, c.foreclosure_charge_amount, r.principal,
         r.fc_collected,
         CASE WHEN l.barred THEN 0 ELSE coalesce(TRY_CAST({{foreclosure_charge_pct}}[l.rate_type] AS DOUBLE), 0) END AS pct
  FROM silver_closed_loan_list c JOIN l USING (lan) LEFT JOIN r USING (lan)
  WHERE c.closure_type = 'FORECLOSURE'),
pp AS (
  SELECT c.lan, c.receipt_no, c.receipt_date, c.part_payment_amount, c.prepayment_charge_amount, l.barred,
         EXISTS (SELECT 1 FROM silver_audit_trail_change_log a
                 WHERE a.lan = c.lan AND upper(a.field_changed) IN ('EMI_AMOUNT', 'TENURE_MONTHS', 'EMI', 'TENURE')
                   AND CAST(a.change_date AS DATE) BETWEEN c.receipt_date
                       AND c.receipt_date + to_days(CAST({{recast_days}} AS INTEGER))) AS recast
  FROM silver_collection_report c JOIN l USING (lan)
  WHERE coalesce(c.part_payment_amount, 0) > 0)
SELECT lan AS entity_id, event_date, 'foreclosure' AS event,
       round(coalesce(principal, outstanding_at_closure - foreclosure_charge_amount) * pct / 100, 2) AS expected,
       foreclosure_charge_amount AS actual,
       foreclosure_charge_amount
         - round(coalesce(principal, outstanding_at_closure - foreclosure_charge_amount) * pct / 100, 2) AS difference,
       outstanding_at_closure AS amount_at_risk,
       'foreclosure charge differs from policy' AS reason, 'High' AS severity
FROM fc
WHERE (principal IS NOT NULL AND abs(foreclosure_charge_amount - principal * pct / 100) > {{tolerance_abs}})
   OR (principal IS NULL AND abs(foreclosure_charge_amount / nullif(outstanding_at_closure - foreclosure_charge_amount, 0) * 100 - pct)
       > {{estimate_tolerance_pct}})
   OR (fc_collected IS NOT NULL AND abs(fc_collected - foreclosure_charge_amount) > {{tolerance_abs}})
UNION ALL
SELECT lan, receipt_date, 'part-prepayment', NULL, prepayment_charge_amount, NULL, part_payment_amount,
       CASE WHEN barred AND coalesce(prepayment_charge_amount, 0) > 0 THEN 'prepayment charge on a barred loan'
            ELSE 'no EMI / tenure recast after part-prepayment' END,
       CASE WHEN barred AND coalesce(prepayment_charge_amount, 0) > 0 THEN 'High' ELSE 'Medium' END
FROM pp
WHERE (barred AND coalesce(prepayment_charge_amount, 0) > 0) OR NOT recast
