-- AC-07 Tenure Recompute: tenure = months from first EMI to maturity + 1; tenure within
-- the product minimum and maximum.
-- requires: loan_master
WITH l AS (
  SELECT l.*, mdiff(first_emi_date, maturity_date) + 1 AS tenure_calc,
         coalesce({{tenure_min_months}}, p.min_tenure_months) AS tmin,
         coalesce({{tenure_max_months}}, p.max_tenure_months) AS tmax
  FROM v_loan l LEFT JOIN silver_product_master_rate_grid p USING (product_code))
SELECT lan AS entity_id, tenure_calc AS expected, tenure_months AS actual,
       tenure_months - tenure_calc AS difference, tmin, tmax,
       CASE WHEN tenure_months IS DISTINCT FROM tenure_calc THEN 'tenure differs from first EMI to maturity'
            ELSE 'tenure outside product range' END AS reason,
       _row_no AS source_row_no
FROM l
WHERE tenure_months IS DISTINCT FROM tenure_calc OR tenure_months < tmin OR tenure_months > tmax
