-- AC-15 Collateral Consistency: secured products (LTV cap above 0) need a collateral ID
-- and value at least the loan; unsecured products should carry no collateral.
-- requires: loan_master, product_master_rate_grid
SELECT l.lan AS entity_id, l.product_code, l.asset_id, l.asset_cost, l.disbursed_amount AS amount_at_risk,
       CASE WHEN p.max_ltv_pct > 0 AND (l.asset_id IS NULL OR coalesce(l.asset_cost, 0) <= 0)
              THEN 'secured product with no collateral ID or value'
            WHEN p.max_ltv_pct > 0 THEN 'collateral value below the loan'
            ELSE 'unsecured product carries collateral' END AS reason,
       l._row_no AS source_row_no
FROM v_loan l JOIN silver_product_master_rate_grid p USING (product_code)
WHERE (p.max_ltv_pct > 0 AND (l.asset_id IS NULL OR coalesce(l.asset_cost, 0) <= 0
                              OR l.asset_cost < l.disbursed_amount))
   OR (coalesce(p.max_ltv_pct, 0) = 0 AND (l.asset_id IS NOT NULL OR l.asset_cost > 0))
