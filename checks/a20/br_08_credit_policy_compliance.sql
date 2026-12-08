-- BR-08 Credit Policy Compliance: bureau score below the product cut-off, or FOIR above the
-- product maximum (Product Master / Rate Grid, else credit_policy_cutoffs). Breaches with no
-- recorded deviation are High; recorded deviations are Low.
-- requires: loan_master, product_master_rate_grid
WITH l AS (
  SELECT l.lan, l.product_code, l.bureau_score, l.foir_pct, coalesce(l.monthly_income, c.monthly_income) AS monthly_income,
         l.emi_amount, l.deviation_flag,
         coalesce(p.bureau_cutoff_score,
                  TRY_CAST(({{credit_policy_cutoffs}})[l.product_code]['bureau_cutoff_score'] AS INTEGER)) AS cutoff,
         coalesce(p.max_foir_pct,
                  TRY_CAST(({{credit_policy_cutoffs}})[l.product_code]['max_foir_pct'] AS DOUBLE)) AS max_foir
  FROM v_loan l
  LEFT JOIN (SELECT DISTINCT ON (product_code) * FROM silver_product_master_rate_grid) p USING (product_code)
  LEFT JOIN v_customer c ON c.customer_id = l.customer_id)
SELECT lan AS entity_id, product_code, bureau_score, cutoff AS bureau_cutoff_score, foir_pct,
       max_foir AS max_foir_pct, monthly_income AS amount_at_risk, deviation_flag,
       concat_ws('; ', CASE WHEN bureau_score < cutoff THEN 'bureau score below cut-off' END,
                       CASE WHEN foir_pct > max_foir THEN 'FOIR above maximum' END) AS reason,
       CASE WHEN coalesce(deviation_flag, false) THEN 'Low' ELSE 'High' END AS severity
FROM l
WHERE bureau_score < cutoff OR foir_pct > max_foir
