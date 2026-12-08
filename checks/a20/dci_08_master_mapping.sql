-- DCI-08 Master Mapping: product, branch and scheme codes in the Loan Master that are not
-- in the Product Master / Branch Master, and income GLs with no product.
-- requires: loan_master, product_master_rate_grid
SELECT lan AS entity_id, 'lan' AS entity_type,
       concat_ws('; ',
         CASE WHEN product_code IS NULL OR product_code NOT IN
              (SELECT product_code FROM silver_product_master_rate_grid WHERE product_code IS NOT NULL)
              THEN 'product ' || coalesce(product_code, '(blank)') || ' not in Product Master' END,
         CASE WHEN (SELECT count(*) FROM silver_branch_master) > 0 AND (branch_code IS NULL OR
              branch_code NOT IN (SELECT branch_code FROM silver_branch_master WHERE branch_code IS NOT NULL))
              THEN 'branch ' || coalesce(branch_code, '(blank)') || ' not in Branch Master' END,
         CASE WHEN scheme_code IS NOT NULL AND scheme_code NOT IN
              (SELECT scheme_code FROM silver_product_master_rate_grid WHERE scheme_code IS NOT NULL)
              THEN 'scheme ' || scheme_code || ' not in Product Master' END) AS reason,
       product_code, branch_code, scheme_code, _row_no AS source_row_no, _load_id AS source_load_id
FROM v_loan
WHERE product_code IS NULL
   OR product_code NOT IN (SELECT product_code FROM silver_product_master_rate_grid WHERE product_code IS NOT NULL)
   OR ((SELECT count(*) FROM silver_branch_master) > 0 AND (branch_code IS NULL OR
       branch_code NOT IN (SELECT branch_code FROM silver_branch_master WHERE branch_code IS NOT NULL)))
   OR (scheme_code IS NOT NULL AND scheme_code NOT IN
       (SELECT scheme_code FROM silver_product_master_rate_grid WHERE scheme_code IS NOT NULL))
UNION ALL
SELECT DISTINCT gl_code || '|' || coalesce(product_code, '(blank)'), 'gl_account',
       'income GL with no valid product', product_code, NULL, NULL, NULL, NULL
FROM silver_gl_tb
WHERE gl_code LIKE '4%' AND (product_code IS NULL OR product_code NOT IN
      (SELECT product_code FROM silver_product_master_rate_grid WHERE product_code IS NOT NULL))
