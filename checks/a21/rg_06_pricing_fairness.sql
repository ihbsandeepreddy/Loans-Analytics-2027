-- RG-06 Pricing Fairness: loans priced outside the rate grid's band for the product, and
-- loans whose ROI is more than dispersion_sd standard deviations from the mean of loans of
-- the same product and risk grade (RBI Fair Practices Code / interest rate model).
-- requires: loan_master, product_master_rate_grid
-- param dispersion_sd = 3
WITH l AS (
  SELECT m.lan, m.product_code, coalesce(m.risk_grade, 'ungraded') AS grade, m.roi_pct, m.disbursed_amount,
         g.min_roi_pct, g.max_roi_pct, m._row_no
  FROM v_loan m LEFT JOIN silver_product_master_rate_grid g USING (product_code)
  ),
s AS (
  SELECT *, avg(roi_pct) OVER w AS mu, stddev_samp(roi_pct) OVER w AS sd, count(*) OVER w AS n
  FROM l WINDOW w AS (PARTITION BY product_code, grade))
SELECT lan AS entity_id, product_code, grade AS risk_grade, roi_pct AS actual,
       CASE WHEN roi_pct < min_roi_pct THEN min_roi_pct WHEN roi_pct > max_roi_pct THEN max_roi_pct
            ELSE round(mu, 2) END AS expected,
       disbursed_amount AS amount_at_risk, _row_no AS source_row_no,
       CASE WHEN roi_pct < min_roi_pct OR roi_pct > max_roi_pct THEN 'ROI outside the board-approved rate band for the product'
            ELSE 'ROI far from loans of the same product and risk grade' END AS reason,
       CASE WHEN roi_pct > max_roi_pct THEN 'High' ELSE 'Medium' END AS severity
FROM s
WHERE roi_pct < min_roi_pct OR roi_pct > max_roi_pct
   OR (n >= 20 AND sd > 0 AND abs(roi_pct - mu) > {{dispersion_sd}} * sd)
