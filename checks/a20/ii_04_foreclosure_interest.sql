-- II-04 Foreclosure Interest: foreclosure charges per policy: foreclosure_charge_pct of
-- the principal foreclosed (FIXED / FLOATING), and none on floating-rate loans to
-- individuals for non-business purposes (RBI). The principal comes from the foreclosure
-- receipt when it is in the Collection Report, else is estimated from the closure amount
-- (a looser tolerance applies).
-- requires: closed_loan_list, loan_master
-- param foreclosure_charge_pct = {'FIXED': 4.0, 'FLOATING': 2.0}
-- param tolerance_abs = 1
-- param estimate_tolerance_pct = 0.25
WITH r AS (
  SELECT lan, sum(principal_allocated) AS principal, sum(foreclosure_charge_amount) AS fc_collected
  FROM silver_collection_report WHERE coalesce(foreclosure_charge_amount, 0) > 0 GROUP BY lan),
c AS (
  SELECT c.lan, c.closure_date, c.outstanding_at_closure, c.foreclosure_charge_amount, l.rate_type,
         l.borrower_type, l.loan_purpose, l.roi_pct, r.principal, r.fc_collected,
         CASE WHEN l.rate_type = 'FLOATING' AND upper(coalesce(l.borrower_type, '')) = 'INDIVIDUAL'
                   AND upper(coalesce(l.loan_purpose, '')) <> 'BUSINESS' THEN 0
              ELSE coalesce(TRY_CAST({{foreclosure_charge_pct}}[l.rate_type] AS DOUBLE), 0) END AS pct
  FROM silver_closed_loan_list c JOIN v_loan l USING (lan) LEFT JOIN r USING (lan)
  WHERE c.closure_type = 'FORECLOSURE')
SELECT lan AS entity_id, closure_date, pct AS policy_pct,
       round(coalesce(principal, outstanding_at_closure - foreclosure_charge_amount) * pct / 100, 2) AS expected,
       foreclosure_charge_amount AS actual,
       foreclosure_charge_amount - round(coalesce(principal, outstanding_at_closure - foreclosure_charge_amount) * pct / 100, 2)
         AS difference,
       outstanding_at_closure AS amount_at_risk,
       CASE WHEN principal IS NULL THEN 'charge differs from policy (principal estimated)'
            ELSE 'charge differs from policy' END AS reason
FROM c
WHERE (principal IS NOT NULL AND abs(foreclosure_charge_amount - principal * pct / 100) > {{tolerance_abs}})
   OR (principal IS NULL AND abs(foreclosure_charge_amount / nullif(outstanding_at_closure - foreclosure_charge_amount, 0) * 100 - pct)
       > {{estimate_tolerance_pct}})
   OR (fc_collected IS NOT NULL AND abs(fc_collected - foreclosure_charge_amount) > {{tolerance_abs}})
