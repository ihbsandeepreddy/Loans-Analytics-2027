-- AC-04 LTV Check: loan / asset cost above the product LTV cap (or ltv_cap_pct), and
-- loans larger than the asset cost.
-- requires: loan_master
WITH l AS (
  SELECT l.*, coalesce({{ltv_cap_pct}}, p.max_ltv_pct) AS cap,
         round(l.sanction_amount / nullif(l.asset_cost, 0) * 100, 2) AS ltv_pct
  FROM v_loan l LEFT JOIN silver_product_master_rate_grid p USING (product_code))
SELECT lan AS entity_id, product_code, asset_cost, sanction_amount, cap AS expected,
       ltv_pct AS actual, ltv_pct - cap AS difference, disbursed_amount AS amount_at_risk,
       CASE WHEN sanction_amount > asset_cost THEN 'loan larger than asset cost'
            ELSE 'LTV above cap' END AS reason,
       _row_no AS source_row_no
FROM l
WHERE asset_cost > 0 AND cap > 0 AND (ltv_pct > cap OR sanction_amount > asset_cost)
